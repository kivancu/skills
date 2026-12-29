from checkout import capture_status


def receipt_message(status):
    labels = {"paid": "Payment complete", "failed": "Please retry"}
    return labels[status]


def checkout_receipt(timed_out):
    return receipt_message(capture_status(timed_out))
