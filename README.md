# Richard's Health: dashboard code

TODO
====

1. Check Google Analytics
2. Put in influencers Dr Boodhooa and Jamie
3. Put in Forum
4. Put in marketing connections
5. Automate Social Media
6. Email updates

Where the data comes from:

- Wearables, data status and medicines: read live from `HealthSync/dashboard_export/`, so the preview shows whatever the daily refresh last made.
- NHS test results: `NHS record/nhs_results.csv`. Masthead photos: `My Photos/mast_photos.csv`.
- NHS medicines, conditions and events, and the fonts: copies in `data/` here (taken from the dashboard on 26 Nov 2026).
- `data/` also holds a copy of every other file (26 Nov 2026), so the folder runs on any computer with Python 3.
  On another computer those copies are used; on Richard's Mac the live files above take priority.
