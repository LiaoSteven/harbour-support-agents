# Scope and acceptance

A local-first operations console for a fictional Hong Kong subscription service.

| Slice | Acceptance from the public interface |
| --- | --- |
| Route | A verified customer asks for order status and refund terms and sees separate specialist events, tool receipts and a final answer through SSE. |
| Authorize | A customer who names another account's order gets an indistinguishable not-found result. User text cannot grant tool access or change account scope. |
| Recall | A follow-up in the same session can reuse its most recent verified order. A different account or session cannot access that context. |
| Degrade | A failing or timed-out tool surfaces a degraded result and human handoff. The other specialist's verified evidence remains available. |
| Review | Run events show routing, execution, evidence checks and completion. No tool changes an account or issues a refund. |

The desktop reviewer can submit a case and inspect the trace alongside the answer. The primary action is Run case. Account and scenario controls stay secondary. The palette uses neutral paper, indigo accents and a dark trace panel. Empty, running, blocked, degraded and complete states have distinct text feedback.
