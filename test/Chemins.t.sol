// SPDX-License-Identifier: BUSL-1.1
pragma solidity ^0.8.28;

import {Test, console2} from "forge-std/Test.sol";
import {AuthCaptureEscrow} from "commerce-payments/AuthCaptureEscrow.sol";
import {PreApprovalPaymentCollector} from "commerce-payments/collectors/PreApprovalPaymentCollector.sol";
import {OperatorRefundCollector} from "commerce-payments/collectors/OperatorRefundCollector.sol";
import {PaymentOperator} from "x402r/operator/payment/PaymentOperator.sol";
import {PaymentOperatorFactory} from "x402r/operator/PaymentOperatorFactory.sol";
import {PreActionConditionNotMet} from "x402r/operator/types/Errors.sol";
import {ReceiverRefundCollector} from "x402r/collectors/ReceiverRefundCollector.sol";
import {ProtocolFeeConfig} from "x402r/plugins/fees/ProtocolFeeConfig.sol";
import {RequestStatus} from "x402r/requests/types/Types.sol";
import {OnlyOperator} from "x402r/types/Errors.sol";
import {MockERC20} from "x402r-test/mocks/MockERC20.sol";
import {IRegistre} from "../src/IRegistre.sol";
import {RevokeHook} from "../src/RevokeHook.sol";
import {Registre} from "../src/Registre.sol";
import {DeployBase} from "../script/Deploy.s.sol";

contract CheminsTest is Test, DeployBase {
    uint256 constant W = 1 days;
    uint120 constant MONTANT = 100e18;

    AuthCaptureEscrow escrow;
    PaymentOperatorFactory factory;
    PaymentOperator operateur;
    PreApprovalPaymentCollector collecteur;
    ReceiverRefundCollector collecteurRefund;
    MockERC20 token;
    Registre registre;
    Systeme s;

    address alice = makeAddr("alice");
    address bob = makeAddr("bob");
    address arbitre = makeAddr("arbitre");
    address intrus = makeAddr("intrus");

    function setUp() public {
        escrow = new AuthCaptureEscrow();
        ProtocolFeeConfig frais = new ProtocolFeeConfig(address(0), address(this), address(this));
        factory = new PaymentOperatorFactory(address(escrow), address(frais));
        collecteur = new PreApprovalPaymentCollector(address(escrow));
        collecteurRefund = new ReceiverRefundCollector(address(escrow));
        token = new MockERC20("USDC test", "USDC");
        registre = new Registre(uint64(W));
        registre.setRegistrar(address(this), true);
        s = _cablerOperateur(factory, IRegistre(address(registre)), arbitre, address(this));
        operateur = PaymentOperator(s.operateur);

        token.mint(alice, 1000e18);
        vm.prank(alice);
        token.approve(address(collecteur), type(uint256).max);
        // Indispensable pour tout refund : Bob autorise le collecteur a reprendre les fonds.
        vm.prank(bob);
        token.approve(address(collecteurRefund), type(uint256).max);
    }

    // ---------------- outils ----------------

    function _info(address op) internal view returns (AuthCaptureEscrow.PaymentInfo memory) {
        return AuthCaptureEscrow.PaymentInfo({
            operator: op,
            payer: alice,
            receiver: bob,
            token: address(token),
            maxAmount: MONTANT,
            preApprovalExpiry: uint48(block.timestamp + 1 hours),
            authorizationExpiry: uint48(block.timestamp + 2 days),
            refundExpiry: uint48(block.timestamp + 30 days),
            minFeeBps: 0,
            maxFeeBps: 0,
            feeReceiver: op,
            salt: 1
        });
    }

    /// Alice paie, puis le "facilitateur" inscrit le paiement.
    function _payer(address op) internal returns (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) {
        p = _info(op);
        id = escrow.getHash(p);
        vm.prank(alice);
        collecteur.preApprove(p);
        PaymentOperator(op).authorize(p, MONTANT, address(collecteur), "");
        registre.register(id);
    }

    function _capture(AuthCaptureEscrow.PaymentInfo memory p) internal {
        vm.prank(bob);
        PaymentOperator(p.operator).capture(p, MONTANT, "");
    }

    function _refund(AuthCaptureEscrow.PaymentInfo memory p, address qui, uint256 montant) internal {
        vm.prank(qui);
        PaymentOperator(p.operator).refund(p, montant, address(collecteurRefund), "");
    }

    function _verifier(string memory chemin, bytes32 id, IRegistre.Statut attendu) internal view {
        assertEq(uint8(registre.status(id)), uint8(attendu));
        console2.log(chemin, attendu == IRegistre.Statut.REVOKED ? "-> REVOKED" : "-> FINAL");
    }

    function _motif(bytes32 id) internal view returns (IRegistre.Motif m) {
        (, Registre.Reason r,,,,) = registre.details(id);
        m = IRegistre.Motif(uint8(r));
    }

    // ---------------- les chemins du tableau ----------------

    function test_refund_apresCapture_revoked() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        _capture(p);
        _refund(p, bob, MONTANT);
        _verifier("refund", id, IRegistre.Statut.REVOKED);
        assertEq(uint8(_motif(id)), uint8(IRegistre.Motif.REFUND));
        assertEq(token.balanceOf(alice), 1000e18);
    }

    function test_void_avantCapture_revoked() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        vm.prank(bob);
        operateur.void(p, "");
        _verifier("void", id, IRegistre.Statut.REVOKED);
        assertEq(uint8(_motif(id)), uint8(IRegistre.Motif.AUTHORIZATION_CANCELLED));
        assertEq(token.balanceOf(alice), 1000e18);
    }

    function test_reclaim_parAcheteur_final() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        vm.warp(p.authorizationExpiry);
        vm.prank(alice);
        escrow.reclaim(p);
        assertEq(token.balanceOf(alice), 1000e18); // Alice a recupere l'argent...
        _verifier("reclaim", id, IRegistre.Statut.FINAL); // ...mais le registre l'ignore
    }

    function test_arbitre_viaRefundRequest_avantCapture() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        vm.prank(alice);
        s.refundRequest.requestRefund(p, MONTANT);
        vm.prank(arbitre);
        operateur.void(p, "");
        _verifier("arbitre (void)", id, IRegistre.Statut.REVOKED);
        assertEq(uint8(_motif(id)), uint8(IRegistre.Motif.AUTHORIZATION_CANCELLED));
        assertEq(uint8(s.refundRequest.getRefundRequestStatus(p)), uint8(RequestStatus.Approved));
    }

    function test_arbitre_viaRefundRequest_apresCapture() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        _capture(p);
        vm.prank(alice);
        s.refundRequest.requestRefund(p, MONTANT);
        _refund(p, arbitre, MONTANT);
        _verifier("arbitre (refund)", id, IRegistre.Statut.REVOKED);
        assertEq(uint8(_motif(id)), uint8(IRegistre.Motif.REFUND));
        // Constat : RefundRequest n'est branche que sur void, la demande reste Pending.
        assertEq(uint8(s.refundRequest.getRefundRequestStatus(p)), uint8(RequestStatus.Pending));
    }

    function test_E1_operateurNonCable_final() public {
        PaymentOperatorFactory.OperatorConfig memory c;
        c.feeReceiver = address(this);
        address nu = factory.deployOperator(c);
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(nu);
        _capture(p);
        _refund(p, bob, MONTANT);
        vm.warp(block.timestamp + W);
        _verifier("E1 operateur non cable", id, IRegistre.Statut.FINAL);
    }

    function test_E7_simpleTransfert_final() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        _capture(p);
        vm.prank(bob);
        token.transfer(alice, MONTANT);
        vm.warp(block.timestamp + W);
        _verifier("E7 simple transfert", id, IRegistre.Statut.FINAL);
    }

    // ---------------- securite et cas limites ----------------

    function test_run_refuseUnInconnu() public {
        (AuthCaptureEscrow.PaymentInfo memory p,) = _payer(s.operateur);
        vm.startPrank(intrus);
        vm.expectRevert(OnlyOperator.selector);
        s.hookRefund.run(p, MONTANT, intrus, "");
        vm.expectRevert(OnlyOperator.selector);
        s.hookVoid.run(p, MONTANT, intrus, "");
        vm.stopPrank();
    }

    function test_run_refuseUnAutreOperateur() public {
        AuthCaptureEscrow.PaymentInfo memory p = _info(intrus);
        vm.prank(intrus);
        vm.expectRevert(OnlyOperator.selector);
        s.hookRefund.run(p, MONTANT, intrus, "");
    }

    function test_refund_refuseUnInconnu() public {
        (AuthCaptureEscrow.PaymentInfo memory p,) = _payer(s.operateur);
        _capture(p);
        vm.prank(intrus);
        vm.expectRevert(PreActionConditionNotMet.selector);
        operateur.refund(p, MONTANT, address(collecteurRefund), "");
    }

    function test_fixerOperateur_uneSeuleFois() public {
        vm.expectRevert(RevokeHook.OperateurDejaFixe.selector);
        s.hookRefund.fixerOperateur(intrus);
    }

    function test_deuxRefundsPartiels_neBloquentPas() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        _capture(p);
        _refund(p, bob, MONTANT / 2);
        _refund(p, bob, MONTANT / 2); // le registre ignore la 2e revocation, le refund passe
        assertEq(token.balanceOf(alice), 1000e18);
        assertEq(uint8(registre.status(id)), uint8(IRegistre.Statut.REVOKED));
    }

    // ---------------- autres chemins : contourner l'operateur ou son collecteur ----------------

    function test_autreChemin_refundDirectSurEscrow_refuse() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        _capture(p);
        // L'escrow n'accepte refund que de l'operateur du paiement : pas de chemin sans hook.
        vm.prank(bob);
        vm.expectRevert(abi.encodeWithSelector(AuthCaptureEscrow.InvalidSender.selector, bob, s.operateur));
        escrow.refund(p, MONTANT, address(collecteurRefund), "");
        assertEq(uint8(registre.status(id)), uint8(Registre.Status.PROVISIONAL));
    }

    function test_autreChemin_voidDirectSurEscrow_refuse() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        vm.prank(bob);
        vm.expectRevert(abi.encodeWithSelector(AuthCaptureEscrow.InvalidSender.selector, bob, s.operateur));
        escrow.void(p);
        assertEq(uint8(registre.status(id)), uint8(Registre.Status.PROVISIONAL));
    }

    function test_autreChemin_operatorRefundCollector_refuse() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        _capture(p);
        OperatorRefundCollector autre = new OperatorRefundCollector(address(escrow));
        // Ce collecteur preleve sur l'operateur, qui ne donne jamais d'allowance : le refund echoue.
        vm.prank(bob);
        vm.expectRevert();
        operateur.refund(p, MONTANT, address(autre), "");
        assertEq(uint8(registre.status(id)), uint8(Registre.Status.PROVISIONAL));
        assertEq(token.balanceOf(alice), 1000e18 - MONTANT);
    }

    function test_gasTropFaible_neContournePasLeHook() public {
        (AuthCaptureEscrow.PaymentInfo memory p, bytes32 id) = _payer(s.operateur);
        _capture(p);
        // Quel que soit le gas fourni : soit tout echoue, soit le paiement est revoque.
        for (uint256 g = 60_000; g <= 400_000; g += 1_000) {
            uint256 snap = vm.snapshotState();
            vm.prank(bob);
            try operateur.refund{gas: g}(p, MONTANT, address(collecteurRefund), "") {
                assertEq(uint8(registre.status(id)), uint8(IRegistre.Statut.REVOKED));
            } catch {}
            vm.revertToState(snap);
        }
    }
}
