# Safe Live Release Plan (Part A Bonus)

1. **Preview in staging before merging:** Deploy the branch to a preview URL (e.g., Netlify/Vercel preview or Shopify theme preview link) and verify both `?product=classic` and `?product=hazelnut`, plus offer banner boundary dates (`?date=2026-12-01` vs `?date=2027-01-01`).
2. **Automated smoke checks:** Run visual/layout checks at `375×812` mobile viewport (ensuring zero horizontal overflow) and validate JSON schemas (`classic_cold_brew.json`, `hazelnut_cold_brew.json`, `offers.json`) in CI so a malformed quote or missing field blocks deploy.
3. **Zero-downtime rollout & instant undo:** Keep `offers.json` decoupled from the code deploy. To turn off a broken promo immediately without redeploying code, set `end_date` to yesterday's date in `offers.json`; to roll back a UI regression, revert the single static deploy/commit to the previous immutable release.
