# AquaSentinel frontend

Use Node 24. Run npm ci then npm run dev -- --host 127.0.0.1 --port 5173 --strictPort. The client defaults to the Render API. Override VITE_API_BASE_URL in .env.local for another backend. Keep credentials out of Vite variables.

Run npm test for type checking and npm run build to bundle. Routes use hash navigation. The statewide dashboard and nearby comparison are separate from historical pilot alerts. Research metrics are static. Use the language switch for Tamil or English. Station names and scientific identifiers retain the source spelling.

