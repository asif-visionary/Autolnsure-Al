# Phase 6 Payment State Machines

## 1. PaymentOrder (`ORDER_TRANSITIONS`)
| Current State | Allowed Targets |
|---|---|
| `created` | `order_pending`, `order_created`, `expired`, `cancelled`, `payment_failed` |
| `order_pending` | `order_created`, `expired`, `cancelled`, `payment_failed` |
| `order_created` | `checkout_initiated`, `payment_pending`, `verification_pending`, `payment_authorized`, `payment_captured`, `payment_failed`, `verification_failed`, `expired`, `cancelled` |
| `checkout_initiated` | `payment_pending`, `verification_pending`, `payment_authorized`, `payment_captured`, `payment_failed`, `verification_failed`, `expired`, `cancelled` |
| `payment_pending` | `verification_pending`, `payment_authorized`, `payment_captured`, `payment_failed`, `verification_failed`, `expired` |
| `verification_pending` | `payment_authorized`, `payment_captured`, `payment_failed`, `verification_failed` |
| `payment_authorized` | `payment_captured`, `payment_failed`, `refund_pending`, `refunded` |
| `payment_captured` | `refund_pending`, `partially_refunded`, `refunded`, `disputed` |
| `payment_failed` | `checkout_initiated`, `payment_pending`, `payment_captured` |
| `verification_failed` | `verification_pending`, `payment_captured`, `payment_failed` |
| `refund_pending` | `partially_refunded`, `refunded`, `payment_captured` |
| `partially_refunded` | `refund_pending`, `partially_refunded`, `refunded`, `disputed` |
| `refunded` | `disputed` |
| `disputed` | `payment_captured`, `refunded` |
| `expired`, `cancelled` | *(terminal — no transitions)* |

## 2. Payment (`PAYMENT_TRANSITIONS`)
| Current State | Allowed Targets |
|---|---|
| `payment_authorized` | `payment_captured`, `payment_failed`, `refunded` |
| `payment_captured` | `refund_pending`, `partially_refunded`, `refunded`, `disputed` *(cannot downgrade to `payment_failed`)* |
| `payment_failed` | `payment_captured` |
| `refund_pending` | `partially_refunded`, `refunded`, `payment_captured` |
| `partially_refunded` | `refund_pending`, `partially_refunded`, `refunded`, `disputed` |
| `refunded` | `disputed` |
| `disputed` | `payment_captured`, `refunded` |

## 3. PremiumObligation (`OBLIGATION_TRANSITIONS`)
| Current State | Allowed Targets |
|---|---|
| `unpaid` | `payment_pending`, `paid`, `failed`, `overdue`, `waived`, `cancelled` |
| `payment_pending` | `paid`, `failed`, `unpaid`, `cancelled` |
| `failed` | `payment_pending`, `paid`, `unpaid`, `cancelled` |
| `overdue` | `payment_pending`, `paid`, `waived`, `cancelled` |
| `paid`, `waived`, `cancelled` | *(terminal)* |

## 4. Refund (`REFUND_TRANSITIONS`)
| Current State | Allowed Targets |
|---|---|
| `requested` | `approved`, `refund_pending`, `processing`, `rejected`, `failed` |
| `approved` | `refund_pending`, `processing`, `completed`, `failed` |
| `refund_pending` | `processing`, `completed`, `failed` |
| `processing` | `completed`, `failed` |
| `failed` | `approved`, `refund_pending`, `processing` |
| `completed`, `rejected` | *(terminal)* |

```mermaid
flowchart TD
    O1["created -> order_created"] --> O2["checkout_initiated / payment_pending"]
    O2 --> O3["payment_authorized"]
    O2 --> O4["payment_captured"]
    O3 --> O4
    O4 --> R1["refund_pending -> partially_refunded / refunded"]
    O2 --> F1["payment_failed (cannot overwrite payment_captured)"]
```
