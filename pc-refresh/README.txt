SGX Refresh - keeps the Announcements tab of the Trading Ops Dashboard up to date
=================================================================================

Dashboard: https://asia-index-board.netlify.app/ops/

At each new desk
  1. Double-click "Start SGX refresh.bat".
     The first time on a PC it sets itself up (about 1 minute, no admin rights needed),
     then runs one refresh so you can see it work.
  2. Leave the PC on. It refreshes every hour, 7:38 AM to 5:38 PM on weekdays,
     while you're logged in.
  3. Before you leave that desk, double-click "Stop SGX refresh.bat".

Other
  - "Refresh now.bat" runs one refresh straight away with the browser window showing.
  - The log is at %LOCALAPPDATA%\SGXRefresh\log.txt
  - Corporate actions and the STI don't need this folder. The dashboard fetches them itself.
  - config.json holds the upload key. Keep this folder private (your OneDrive is fine).
