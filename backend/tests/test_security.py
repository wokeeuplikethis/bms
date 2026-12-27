from app.core.security import hash_password, verify_password


def test_password_hash_is_not_plaintext():
    password = "correct-horse-battery-staple"
    encoded = hash_password(password)
    assert encoded != password
    assert verify_password(encoded, password)


def test_wrong_password_is_rejected():
    encoded = hash_password("correct-horse-battery-staple")
    assert not verify_password(encoded, "incorrect-password")
