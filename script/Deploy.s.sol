// SPDX-License-Identifier: BUSL-1.1
pragma solidity ^0.8.28;

import {Script, console2} from "forge-std/Script.sol";
import {AuthCaptureEscrow} from "commerce-payments/AuthCaptureEscrow.sol";
import {ERC3009PaymentCollector} from "commerce-payments/collectors/ERC3009PaymentCollector.sol";
import {PaymentOperatorFactory} from "x402r/operator/PaymentOperatorFactory.sol";
import {ReceiverRefundCollector} from "x402r/collectors/ReceiverRefundCollector.sol";
import {OperatorRefundCollector} from "commerce-payments/collectors/OperatorRefundCollector.sol";
import {ProtocolFeeConfig} from "x402r/plugins/fees/ProtocolFeeConfig.sol";
import {ICondition} from "x402r/plugins/conditions/ICondition.sol";
import {OrCondition} from "x402r/plugins/conditions/combinators/OrCondition.sol";
import {ReceiverCondition} from "x402r/plugins/conditions/access/ReceiverCondition.sol";
import {StaticAddressCondition} from "x402r/plugins/conditions/access/static-address/StaticAddressCondition.sol";
import {IHook} from "x402r/plugins/hooks/IHook.sol";
import {HookCombinator} from "x402r/plugins/hooks/combinators/HookCombinator.sol";
import {RefundRequest} from "x402r/requests/refund/RefundRequest.sol";
import {MockERC3009Token} from "commerce-payments-test/mocks/MockERC3009Token.sol";
import {IRegistre} from "../src/IRegistre.sol";
import {RevokeHook} from "../src/RevokeHook.sol";
import {Registre} from "../src/Registre.sol";

/// Logique de deploiement, partagee entre le script et les tests.
abstract contract DeployBase {
    struct Systeme {
        IRegistre registre;
        RevokeHook hookRefund;
        RevokeHook hookVoid;
        RefundRequest refundRequest;
        HookCombinator combinator;
        ICondition vendeurOuArbitre;
        ICondition vendeur;
        address operateur;
    }

    function _cablerOperateur(
        PaymentOperatorFactory factory,
        IRegistre registre,
        address arbitre,
        address feeReceiver
    ) internal returns (Systeme memory s) {
        address escrow = factory.ESCROW();
        bytes32 codehash = keccak256(type(HookCombinator).runtimeCode);

        s.registre = registre;
        s.hookRefund = new RevokeHook(escrow, bytes32(0), registre, IRegistre.Motif.REFUND);
        s.hookVoid = new RevokeHook(escrow, codehash, registre, IRegistre.Motif.AUTHORIZATION_CANCELLED);
        // Le RefundRequest officiel refuse les combinators : on deploie le notre.
        s.refundRequest = new RefundRequest(arbitre, escrow, codehash);

        IHook[] memory hooks = new IHook[](2);
        hooks[0] = s.hookVoid;
        hooks[1] = s.refundRequest;
        s.combinator = new HookCombinator(hooks);

        s.vendeur = new ReceiverCondition();
        ICondition[] memory conditions = new ICondition[](2);
        conditions[0] = s.vendeur;
        conditions[1] = new StaticAddressCondition(arbitre);
        s.vendeurOuArbitre = new OrCondition(conditions);

        PaymentOperatorFactory.OperatorConfig memory c;
        c.feeReceiver = feeReceiver;
        // Sans condition, n'importe qui pourrait encaisser : reserve au vendeur.
        c.capturePreActionCondition = address(s.vendeur);
        c.voidPreActionCondition = address(s.vendeurOuArbitre);
        c.voidPostActionHook = address(s.combinator);
        c.refundPreActionCondition = address(s.vendeurOuArbitre);
        c.refundPostActionHook = address(s.hookRefund);
        s.operateur = factory.deployOperator(c);

        s.hookRefund.fixerOperateur(s.operateur);
        s.hookVoid.fixerOperateur(s.operateur);
        registre.setRevoker(address(s.hookRefund), true);
        registre.setRevoker(address(s.hookVoid), true);
    }
}

/// Variables d'environnement :
///   PRIVATE_KEY (obligatoire), ARBITRE (obligatoire)
///   ESCROW   : escrow deja deploye (Base Sepolia : escrow canonique). Absent = nouvel escrow (anvil).
///   TOKEN    : jeton ERC-3009 (Base Sepolia : USDC). Absent = MockERC3009Token (anvil).
///   REGISTRE : Registre de P1 deja deploye, dont le proprietaire est le deployeur. Absent = nouveau Registre.
///   W        : fenetre w du nouveau Registre, en secondes (defaut 60).
///   FACILITATEUR : adresse autorisee a appeler register (defaut : le deployeur).
/// Ecrit deployment.json, lu par les scripts Python de offchain/.
contract Deploy is Script, DeployBase {
    /// Multicall3, utilise seulement pour les signatures ERC-6492.
    address constant MULTICALL3 = 0xcA11bde05977b3631167028862bE2a173976CA11;

    function run() external {
        uint256 cle = vm.envUint("PRIVATE_KEY");
        address deployeur = vm.addr(cle);
        address arbitre = vm.envAddress("ARBITRE");
        address escrow = vm.envOr("ESCROW", address(0));
        address token = vm.envOr("TOKEN", address(0));
        address adrRegistre = vm.envOr("REGISTRE", address(0));

        vm.startBroadcast(cle);

        if (escrow == address(0)) escrow = address(new AuthCaptureEscrow());
        if (token == address(0)) token = address(new MockERC3009Token("USD Coin", "USDC", 6));
        ProtocolFeeConfig frais = new ProtocolFeeConfig(address(0), deployeur, deployeur);
        PaymentOperatorFactory factory = new PaymentOperatorFactory(escrow, address(frais));
        address payCollector = address(new ERC3009PaymentCollector(escrow, MULTICALL3));
        address refundCollector = address(new ReceiverRefundCollector(escrow));

        IRegistre registre = IRegistre(adrRegistre);
        if (adrRegistre == address(0)) {
            registre = IRegistre(address(new Registre(uint64(vm.envOr("W", uint256(60))))));
        }

        Systeme memory s = _cablerOperateur(factory, registre, arbitre, deployeur);
        registre.setRegistrar(vm.envOr("FACILITATEUR", deployeur), true);

        // E1 : operateur sans aucun hook ni condition.
        PaymentOperatorFactory.OperatorConfig memory nu;
        nu.feeReceiver = deployeur;
        address nonCable = factory.deployOperator(nu);
        // Autre collecteur de remboursement, deploye seulement pour montrer qu'il echoue (mesure 4).
        // Deploye en dernier : les adresses des autres contrats, donc les mesures de gas, ne changent pas.
        address operatorRefundCollector = address(new OperatorRefundCollector(escrow));
        vm.stopBroadcast();

        console2.log("Escrow", escrow);
        console2.log("Token", token);
        console2.log("Factory", address(factory));
        console2.log("ERC3009PaymentCollector", payCollector);
        console2.log("ReceiverRefundCollector", refundCollector);
        console2.log("OperatorRefundCollector", operatorRefundCollector);
        console2.log("Registre", address(s.registre));
        console2.log("RevokeHook refund", address(s.hookRefund));
        console2.log("RevokeHook void", address(s.hookVoid));
        console2.log("RefundRequest", address(s.refundRequest));
        console2.log("HookCombinator", address(s.combinator));
        console2.log("PaymentOperator", s.operateur);
        console2.log("Operateur non cable", nonCable);

        string memory j = "deploiement";
        vm.serializeUint(j, "chainId", block.chainid);
        vm.serializeAddress(j, "escrow", escrow);
        vm.serializeAddress(j, "token", token);
        vm.serializeAddress(j, "payCollector", payCollector);
        vm.serializeAddress(j, "refundCollector", refundCollector);
        vm.serializeAddress(j, "operatorRefundCollector", operatorRefundCollector);
        vm.serializeAddress(j, "registre", address(s.registre));
        vm.serializeAddress(j, "refundRequest", address(s.refundRequest));
        vm.serializeAddress(j, "arbitre", arbitre);
        vm.serializeAddress(j, "operator", s.operateur);
        vm.writeJson(vm.serializeAddress(j, "operatorNotWired", nonCable), "deployment.json");
    }
}
