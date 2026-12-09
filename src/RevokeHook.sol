// SPDX-License-Identifier: BUSL-1.1
pragma solidity ^0.8.28;

import {AuthCaptureEscrow} from "commerce-payments/AuthCaptureEscrow.sol";
import {BaseHook} from "x402r/plugins/hooks/BaseHook.sol";
import {OnlyOperator, ZeroAddress} from "x402r/types/Errors.sol";
import {IRegistre} from "./IRegistre.sol";

/// @title RevokeHook
/// @notice Previent le registre apres un refund ou un void.
/// @dev Deploye DEUX fois : run() ne dit pas quelle action a eu lieu, donc le motif est
///      fixe au constructeur.
///      - instance REFUND : appelee directement par l'operateur (codehash = 0) ;
///      - instance VOID   : appelee via le HookCombinator (codehash du combinator).
contract RevokeHook is BaseHook {
    /// Gas minimal exige : empeche de faire echouer revoke() en limitant le gas.
    uint256 public constant GAS_MIN = 150_000;

    IRegistre public immutable REGISTRE;
    IRegistre.Motif public immutable MOTIF;
    address public immutable ADMIN;

    /// Seul operateur accepte. Fixe une seule fois apres le deploiement.
    address public operateur;

    event RevocationEchouee(bytes32 indexed paymentId, bytes erreur);

    error NonAdmin();
    error OperateurDejaFixe();
    error GasInsuffisant();

    constructor(address escrow, bytes32 codehashCombinator, IRegistre registre, IRegistre.Motif motif)
        BaseHook(escrow, codehashCombinator)
    {
        if (address(registre) == address(0)) revert ZeroAddress();
        REGISTRE = registre;
        MOTIF = motif;
        ADMIN = msg.sender;
    }

    /// L'adresse de l'operateur depend de celle du hook : on la fournit apres coup.
    function fixerOperateur(address _operateur) external {
        if (msg.sender != ADMIN) revert NonAdmin();
        if (operateur != address(0)) revert OperateurDejaFixe();
        if (_operateur == address(0)) revert ZeroAddress();
        operateur = _operateur;
    }

    function run(AuthCaptureEscrow.PaymentInfo calldata paymentInfo, uint256 amount, address caller, bytes calldata)
        external
    {
        // 1. Appelant autorise, paiement de NOTRE operateur, paiement existant dans l'escrow.
        if (paymentInfo.operator != operateur) revert OnlyOperator();
        bytes32 paymentId = _verifyAndHash(paymentInfo); // = ESCROW.getHash(paymentInfo)

        if (gasleft() < GAS_MIN) revert GasInsuffisant();

        // 2. Pas de hash de transaction disponible : la preuve decrit l'action.
        bytes32 preuve = keccak256(abi.encode(paymentId, amount, caller, block.number));

        // 3. Un hook ne doit pas bloquer le remboursement (regle de IHook) :
        //    si le registre refuse (inconnu, deja revoque), on le signale seulement.
        try REGISTRE.revoke(paymentId, MOTIF, preuve) {}
        catch (bytes memory erreur) {
            emit RevocationEchouee(paymentId, erreur);
        }
    }
}
