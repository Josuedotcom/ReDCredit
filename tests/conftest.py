import os

# Debe setearse ANTES de que cualquier test importe redcredit.adapters.auth.jwt
# (vía main.py/auth.py), porque _JWTSettings se instancia a nivel de módulo y
# rechaza el secret por defecto fuera de dev mode (ver adapters/auth/jwt.py).
os.environ.setdefault("JWT_DEV_MODE", "true")
