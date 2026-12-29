from checkout import capture_status


def test_success():
    assert capture_status(False) == "paid"
