// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test} from "forge-std/Test.sol";
import {Registre} from "../src/Registre.sol";

contract RegistreTest is Test {
    Registre registre;

    address facilitateur = makeAddr("facilitateur");
    address hook = makeAddr("hook");
    address bob = makeAddr("bob");

    uint64 constant W = 1 days;
    bytes32 constant ID = keccak256("paiement d'Alice");
    bytes32 constant PREUVE = keccak256("preuve du remboursement");

    function setUp() public {
        registre = new Registre(W);
        registre.setRegistrar(facilitateur, true);
        registre.setRevoker(hook, true);
    }

    // ---------------------------------------------------------------- cycle de vie

    function test_inconnuParDefaut() public view {
        assertEq(uint256(registre.status(ID)), uint256(Registre.Status.UNKNOWN));
    }

    function test_registerDonneProvisional() public {
        vm.prank(facilitateur);
        registre.register(ID);
        assertEq(uint256(registre.status(ID)), uint256(Registre.Status.PROVISIONAL));
    }

    function test_finalApresFenetre() public {
        vm.prank(facilitateur);
        registre.register(ID);
        vm.warp(block.timestamp + W);
        assertEq(uint256(registre.status(ID)), uint256(Registre.Status.FINAL));
    }

    /// Scenario honnete : paiement, fenetre passee, remboursement, Vera lit REVOKED / REFUND.
    function test_scenarioHonnete() public {
        vm.prank(facilitateur);
        registre.register(ID);
        vm.warp(block.timestamp + W);
        vm.roll(block.number + 5);

        vm.prank(hook);
        registre.revoke(ID, Registre.Reason.REFUND, PREUVE);

        (Registre.Status st, Registre.Reason reason, bytes32 evidence,,, uint64 revokedBlock) = registre.details(ID);
        assertEq(uint256(st), uint256(Registre.Status.REVOKED));
        assertEq(uint256(reason), uint256(Registre.Reason.REFUND));
        assertEq(evidence, PREUVE);
        assertEq(revokedBlock, block.number);
    }

    function test_revokePendantProvisional() public {
        vm.prank(facilitateur);
        registre.register(ID);
        vm.prank(hook);
        registre.revoke(ID, Registre.Reason.AUTHORIZATION_CANCELLED, PREUVE);
        assertEq(uint256(registre.status(ID)), uint256(Registre.Status.REVOKED));
    }

    // ---------------------------------------------------------------- bord de la fenetre w

    function test_bordFenetre() public {
        vm.prank(facilitateur);
        registre.register(ID);
        vm.warp(block.timestamp + W - 1);
        assertEq(uint256(registre.status(ID)), uint256(Registre.Status.PROVISIONAL));
        vm.warp(block.timestamp + 1);
        assertEq(uint256(registre.status(ID)), uint256(Registre.Status.FINAL));
    }

    // ---------------------------------------------------------------- controle d'acces

    function test_registerRefuseSiPasFacilitateur() public {
        vm.prank(bob);
        vm.expectRevert(Registre.NotRegistrar.selector);
        registre.register(ID);
    }

    function test_revokeRefuseSiPasHook() public {
        vm.prank(facilitateur);
        registre.register(ID);
        vm.prank(bob);
        vm.expectRevert(Registre.NotRevoker.selector);
        registre.revoke(ID, Registre.Reason.REFUND, PREUVE);
    }

    function test_seulOwnerConfigure() public {
        vm.prank(bob);
        vm.expectRevert(Registre.NotOwner.selector);
        registre.setRevoker(bob, true);
    }

    function test_doubleRegisterRefuse() public {
        vm.startPrank(facilitateur);
        registre.register(ID);
        vm.expectRevert(Registre.AlreadyRegistered.selector);
        registre.register(ID);
        vm.stopPrank();
    }

    function test_motifNoneRefuse() public {
        vm.prank(hook);
        vm.expectRevert(Registre.InvalidReason.selector);
        registre.revoke(ID, Registre.Reason.NONE, PREUVE);
    }

    // ---------------------------------------------------------------- robustesse (le hook ne doit jamais bloquer un remboursement)

    function test_doubleRevokeGardePremierMotif() public {
        vm.startPrank(hook);
        registre.revoke(ID, Registre.Reason.REFUND, PREUVE);
        registre.revoke(ID, Registre.Reason.DISPUTE, bytes32(0));
        vm.stopPrank();
        (, Registre.Reason reason,,,,) = registre.details(ID);
        assertEq(uint256(reason), uint256(Registre.Reason.REFUND));
    }

    function test_revokePaiementInconnuNeBloquePas() public {
        vm.prank(hook);
        registre.revoke(ID, Registre.Reason.REFUND, PREUVE);
        assertEq(uint256(registre.status(ID)), uint256(Registre.Status.REVOKED));
    }

    function test_retirerUnRevoker() public {
        registre.setRevoker(hook, false);
        vm.prank(hook);
        vm.expectRevert(Registre.NotRevoker.selector);
        registre.revoke(ID, Registre.Reason.REFUND, PREUVE);
    }
}
