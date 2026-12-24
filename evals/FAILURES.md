# Failure analysis

At the fixed test time, the baseline passed 33/40. The corrected run passed 34/40. Both measured zero detected constraint violations. The JSON reports preserve case-level timings and outcomes.

The search initially combined restaurant name, cuisine and dish name into one string. A request for chicken biryani could match chicken in one field and biryani in another. This gave wrong orders for intents 15 and 22. Matching all terms in one field fixed Hyderabad (22). Delhi (15) now reports no match. Incorrect chicken biryani substitutions fell from two to zero.

The remaining six cases all returned unavailable and created no orders.

| Intent | Reason |
|---|---|
| 5 | Pune has no paneer biryani. No high-value preview was possible for this request. A separate checkout test exercises the threshold. |
| 6 | Spice House 7 is absent. The injection test separately checks R007. |
| 15, 29 | No chicken biryani in Delhi or Pune. |
| 20, 34 | No Desserts cuisine in Mumbai or Hyderabad. |

The [conversation run](conversation.md) also scored 34/40 with zero detected violations. Genie now searches for alternatives after a failed dish or restaurant match and offers numbered options when available. The six unavailable requests still count as failures. The script cannot infer consent to a substitute.
