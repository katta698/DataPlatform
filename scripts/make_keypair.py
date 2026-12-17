#!/usr/bin/env python3
"""Generate an RSA key pair for Snowflake key-pair authentication.

    python scripts/make_keypair.py

Writes the private key outside the repository, prints the ALTER USER statement
to paste into Snowsight, and prints nothing secret.

Key-pair rather than a password because this series runs an unattended evidence
collector: a password would drag in MFA, and browser SSO needs a SAML IdP a
trial account does not have.

The private key is written unencrypted. That is the normal shape for service
authentication, and the trade-off belongs in the lab's Security section: the
key is a credential on disk, protected by file permissions and nothing else,
and it is why it lives outside the repo and why the user it authenticates
should not be ACCOUNTADMIN once the lab has a dedicated user.
"""
import os
import stat
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

KEY_DIR = Path(os.path.expanduser("~")) / ".snowflake"
PRIVATE = KEY_DIR / "lab_rsa_key.p8"
PUBLIC = KEY_DIR / "lab_rsa_key.pub"


def main():
    if PRIVATE.exists():
        print("already exists: %s" % PRIVATE)
        print("delete it first if you really want a new key")
        pub = PUBLIC.read_text(encoding="utf-8")
    else:
        KEY_DIR.mkdir(parents=True, exist_ok=True)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

        PRIVATE.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        try:
            os.chmod(PRIVATE, stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass

        pub = key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode()
        PUBLIC.write_text(pub, encoding="utf-8")
        print("private key: %s" % PRIVATE)
        print("public key:  %s" % PUBLIC)

    body = "".join(line for line in pub.splitlines()
                   if "-----" not in line).strip()
    if not body:
        sys.exit("public key file is empty: %s" % PUBLIC)

    print("\nRun this in a Snowsight worksheet:\n")
    print("SET me = CURRENT_USER();")
    print("ALTER USER IDENTIFIER($me) SET RSA_PUBLIC_KEY='%s';" % body)
    print("DESC USER IDENTIFIER($me);")
    print("\nThen set, in the shell that runs the lab scripts:")
    print("    SNOWFLAKE_PRIVATE_KEY_PATH=%s" % PRIVATE)


if __name__ == "__main__":
    main()
