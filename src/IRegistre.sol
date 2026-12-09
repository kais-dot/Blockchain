// SPDX-License-Identifier: BUSL-1.1
pragma solidity ^0.8.28;

/// Interface du Registre de P1 (src/Registre.sol). L'ordre des enums est identique.
interface IRegistre {
    enum Statut {
        INCONNU,
        PROVISIONAL,
        FINAL,
        REVOKED
    }

    enum Motif {
        NONE,
        REFUND,
        DISPUTE,
        AUTHORIZATION_CANCELLED,
        DUPLICATE_USE,
        COLLUSION,
        OTHER
    }

    function register(bytes32 paymentId) external;
    function revoke(bytes32 paymentId, Motif motif, bytes32 preuve) external;
    function status(bytes32 paymentId) external view returns (Statut);

    /// Reserve au proprietaire du registre.
    function setRevoker(address account, bool allowed) external;
    function setRegistrar(address account, bool allowed) external;
}
