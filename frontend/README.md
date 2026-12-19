# AquaSentinel frontend

Use Node 24. Run npm ci then npm run dev -- --host 127.0.0.1 --port 5173 --strictPort. The client defaults to the Render API. Override VITE_API_BASE_URL in .env.local for another backend. Keep credentials out of Vite variables.

Run npm test for type checking and npm run build to bundle. Routes use hash navigation. The statewide dashboard and nearby comparison are separate from historical pilot alerts. Research metrics are static. Use the language switch for Tamil or English. Station names and scientific identifiers retain the source spelling.


## Nearby stations and prediction history

On Compare, choose a year and radius and press Use my location. This needs a secure context (HTTPS or localhost) and browser permission. No location is requested on page load. GPS mode uses straight-line distance to the latest station visit for the year. Location stays in memory until leaving Compare, switching to manual mode or refreshing. It is never sent to the AquaSentinel API. OpenStreetMap serves tiles for the viewed area. Manual comparison sends the selected map point to the existing ranking API. Monitoring sites may not be publicly accessible.

AI research keeps up to 50 successful prediction snapshots per browser profile and origin, including station, local run time, last measurement, score, cutoff, decision and model version. Anyone using that profile can see them. Clear history removes all entries after confirmation. Clearing site data also removes them. No cross-device sync or recovery of earlier predictions.

With Chrome installed and the app running, run node nearby-history.cjs from frontend. Pass a site origin as an optional argument. Tests use isolated browser contexts, simulated positions and the historical Chennai sample.
