// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title Registre de revocation des preuves de paiement x402
/// @notice Tableau public : chaque paiement a un statut que n'importe qui (Vera) peut lire.
///         PROVISIONAL a l'enregistrement, FINAL apres la fenetre w, REVOKED apres un remboursement.
contract Registre {
    // ---------------------------------------------------------------- types

    enum Status { UNKNOWN, PROVISIONAL, FINAL, REVOKED }

    enum Reason { NONE, REFUND, DISPUTE, AUTHORIZATION_CANCELLED, DUPLICATE_USE, COLLUSION, OTHER }

    struct Record {
        uint64 registeredAt;      // horodatage de register (0 si jamais enregistre)
        uint64 registeredBlock;   // bloc de register
        uint64 revokedBlock;      // bloc de revoke (0 si pas revoque)
        bool revoked;
        Reason reason;
        bytes32 evidence;         // preuve fournie par l'appelant de revoke
    }

    // ---------------------------------------------------------------- etat

    address public owner;
    uint64 public immutable window;                    // fenetre de contestation w, en secondes

    mapping(address => bool) public isRegistrar;       // qui peut appeler register (facilitateur)
    mapping(address => bool) public isRevoker;         // qui peut appeler revoke (hook)
    mapping(bytes32 => Record) private records;

    // ---------------------------------------------------------------- events

    event Registered(bytes32 indexed paymentId, address indexed by, uint256 blockNumber);
    event Revoked(bytes32 indexed paymentId, Reason reason, bytes32 evidence, address indexed by, uint256 blockNumber);
    event RegistrarSet(address indexed account, bool allowed);
    event RevokerSet(address indexed account, bool allowed);

    // ---------------------------------------------------------------- erreurs

    error NotOwner();
    error NotRegistrar();
    error NotRevoker();
    error AlreadyRegistered();
    error InvalidReason();

    // ---------------------------------------------------------------- constructeur

    constructor(uint64 windowSeconds) {
        owner = msg.sender;
        window = windowSeconds;
    }

    // ---------------------------------------------------------------- administration

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    /// @notice Autorise (ou retire) une adresse a enregistrer des paiements.
    function setRegistrar(address account, bool allowed) external onlyOwner {
        isRegistrar[account] = allowed;
        emit RegistrarSet(account, allowed);
    }

    /// @notice Autorise (ou retire) une adresse a revoquer des paiements (le hook).
    function setRevoker(address account, bool allowed) external onlyOwner {
        isRevoker[account] = allowed;
        emit RevokerSet(account, allowed);
    }

    // ---------------------------------------------------------------- fonctions du cahier des charges

    /// @notice Enregistre un paiement : statut PROVISIONAL, puis FINAL apres la fenetre w.
    function register(bytes32 paymentId) external {
        if (!isRegistrar[msg.sender]) revert NotRegistrar();
        Record storage r = records[paymentId];
        if (r.registeredAt != 0) revert AlreadyRegistered();

        r.registeredAt = uint64(block.timestamp);
        r.registeredBlock = uint64(block.number);
        emit Registered(paymentId, msg.sender, block.number);
    }

    /// @notice Revoque un paiement (remboursement, annulation...).
    /// @dev Ne revert jamais pour un paiement deja revoque ou inconnu : le hook l'appelle pendant
    ///      la transaction de remboursement, et un revert ici bloquerait le remboursement lui-meme.
    ///      Un second revoke est ignore : le premier motif est conserve.
    function revoke(bytes32 paymentId, Reason reason, bytes32 evidence) external {
        if (!isRevoker[msg.sender]) revert NotRevoker();
        if (reason == Reason.NONE) revert InvalidReason();

        Record storage r = records[paymentId];
        if (r.revoked) return;

        r.revoked = true;
        r.reason = reason;
        r.evidence = evidence;
        r.revokedBlock = uint64(block.number);
        emit Revoked(paymentId, reason, evidence, msg.sender, block.number);
    }

    /// @notice Statut d'un paiement, tel que Vera le lit.
    function status(bytes32 paymentId) public view returns (Status) {
        Record storage r = records[paymentId];
        if (r.revoked) return Status.REVOKED;
        if (r.registeredAt == 0) return Status.UNKNOWN;
        if (block.timestamp >= uint256(r.registeredAt) + window) return Status.FINAL;
        return Status.PROVISIONAL;
    }

    /// @notice Statut + motif + preuve + blocs, pour Vera et pour les mesures (delai en blocs).
    function details(bytes32 paymentId)
        external
        view
        returns (
            Status st,
            Reason reason,
            bytes32 evidence,
            uint64 registeredAt,
            uint64 registeredBlock,
            uint64 revokedBlock
        )
    {
        Record storage r = records[paymentId];
        return (status(paymentId), r.reason, r.evidence, r.registeredAt, r.registeredBlock, r.revokedBlock);
    }
}
