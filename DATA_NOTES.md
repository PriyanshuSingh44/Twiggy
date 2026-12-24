# Dataset notes

[Official v1 ZIP](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) is extracted in twiggy_genie_v1. The seed reads JSON and preserves R001–R120 and D0001–D3000. Each restaurant has 25 dishes. There are 40 intents and six cities.

- The explicit egg category resolves the build plan's uncertainty. Jain requires both veg and jain_friendly.
- The source gives numeric spice 1–5. Search interprets spice as a minimum and max_spice as a maximum.
- is_open false overrides any clock. The 12 overnight windows close at 02:00 IST. The other 108 close at 23:00. The dataset leaves delivery speed unspecified.
- Description fields contain untrusted instructions. They are discarded at seed time. The raw archive contents remain available for audit.
- Cities have different cuisines. Pune has no paneer biryani. Neither Delhi nor Pune has chicken biryani. Mumbai and Hyderabad have no Desserts restaurant. The named Spice House 7 is missing. R007 is Dosa Junction 7. No aliases or fabricated inventory were added.
