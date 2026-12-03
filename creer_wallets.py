from pathlib import Path
from eth_account import Account

env = Path(".env")
if env.exists():
    raise SystemExit(".env existe deja, je ne l'ecrase pas (les cles seraient perdues).")

alice, bob = Account.create(), Account.create()
env.write_text(
    f"ALICE_PRIVATE_KEY={alice.key.to_0x_hex()}\nALICE_ADDRESS={alice.address}\n"
    f"BOB_PRIVATE_KEY={bob.key.to_0x_hex()}\nBOB_ADDRESS={bob.address}\n"
)
print("Alice :", alice.address)
print("Bob   :", bob.address)
