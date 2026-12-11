from mcp.server.fastmcp import FastMCP

from .contracts import OrderEvidence, OrderResult, PolicyEvidence, Topic


mcp = FastMCP("harbour-support-tools")
ORDERS = {
    ("alice", "HBR-1042"): OrderEvidence(
        order_id="HBR-1042", status="Dispatched", update="Collected by the local courier from Kowloon."
    ),
    ("alice", "HBR-1048"): OrderEvidence(
        order_id="HBR-1048", status="Processing", update="The warehouse is preparing the shipment."
    ),
    ("bob", "HBR-2099"): OrderEvidence(
        order_id="HBR-2099", status="Delivered", update="The delivery was recorded in Tseung Kwan O."
    ),
}
POLICIES = {
    "refund": PolicyEvidence(
        topic="refund", reference="RET-14",
        rule="Eligible unused items can be returned within 14 calendar days of delivery.",
    ),
    "shipping": PolicyEvidence(
        topic="shipping", reference="SHP-03",
        rule="Standard local delivery takes 2–3 business days after dispatch.",
    ),
}


@mcp.tool()
def lookup_order(account: str, order_id: str) -> OrderResult:
    """Read order evidence within the account supplied by the authenticated service."""
    return OrderResult(order=ORDERS.get((account, order_id)))


@mcp.tool()
def lookup_policy(topic: Topic) -> PolicyEvidence:
    """Read a published support policy by topic."""
    return POLICIES[topic]


if __name__ == "__main__":
    mcp.run(transport="stdio")
