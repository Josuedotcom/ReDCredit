from redcredit.adapters.auth.argon2_hasher import Argon2Hasher


def test_verify_devuelve_true_para_la_password_correcta():
    hasher = Argon2Hasher()
    password_hash = hasher.hash("mi-password-secreta")

    assert hasher.verify("mi-password-secreta", password_hash) is True


def test_verify_devuelve_false_para_password_incorrecta():
    hasher = Argon2Hasher()
    password_hash = hasher.hash("mi-password-secreta")

    assert hasher.verify("otra-password", password_hash) is False


def test_hash_nunca_devuelve_la_password_en_texto_plano():
    hasher = Argon2Hasher()

    password_hash = hasher.hash("mi-password-secreta")

    assert "mi-password-secreta" not in password_hash
    assert password_hash.startswith("$argon2id$")
