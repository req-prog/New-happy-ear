from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
from pathlib import Path
p=Path('vapid.pem')
if p.exists(): raise SystemExit('vapid.pem already exists; keep the existing key')
k=ec.generate_private_key(ec.SECP256R1())
p.write_bytes(k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.TraditionalOpenSSL,serialization.NoEncryption()))
p.chmod(0o600)
print('Created vapid.pem. Keep it private and persistent.')
