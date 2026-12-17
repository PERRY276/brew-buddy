"""Status-aware suggested reply templates for Daily Brew support tickets."""


def build_suggested_reply(customer_name: str, order: dict | None) -> str:
    """Generate an editable draft reply grounded in the customer's latest order status."""
    first_name = (customer_name or "there").split()[0]
    if not order:
        return (
            f"Hi {first_name}, thanks for reaching out to Daily Brew! "
            "Could you please share your order ID (e.g. DB10231) so we can look up your shipment right away?"
        )

    oid = order["order_id"]
    status = order["status"]
    courier = order.get("courier") or "our courier partner"
    awb = order.get("awb") or "pending AWB"
    items = order.get("items") or "your order"

    if status == "packed":
        return (
            f"Hi {first_name}, your order {oid} ({items}) is freshly packed and queued for dispatch! "
            "Orders ship within 1–2 business days and you'll receive the tracking link as soon as it's picked up."
        )
    if status == "shipped":
        return (
            f"Hi {first_name}, your order {oid} ({items}) is currently in transit via {courier} "
            f"(AWB: {awb}). Delivery usually takes 3–7 business days depending on pin code—we're also flagging "
            "this with the courier team to ensure no further delay."
        )
    if status == "delivered":
        return (
            f"Hi {first_name}, our records show order {oid} ({items}) was delivered via {courier} "
            f"(AWB: {awb}). If you haven't received it or if anything arrived damaged, please reply with a photo "
            "within 48 hours and we'll arrange an immediate replacement or full refund."
        )
    if status == "returned":
        return (
            f"Hi {first_name}, we see that order {oid} ({items}) was returned to origin by {courier} "
            f"(AWB: {awb}). Would you prefer us to reship it right away or issue a full refund (₹{order['total']}) "
            "to your original payment method?"
        )
    return (
        f"Hi {first_name}, we're checking on your order {oid} (current status: {status}) and will update you shortly."
    )
