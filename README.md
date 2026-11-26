15-ECTS Masters Project at the Chair of Information Visualization, Otto-Friedrich-Universität Bamberg

Map data copyrighted OpenStreetMap contributors and available from https://www.openstreetmap.org

For evaluation, a single snapshot with no commit history is made public.

## How to play

You don't need to install anything yourself, only an internet connection on the first start.

1. **Download** this project and unzip it.
2. **Start** it:
   - **Windows:** double-click `start.bat`.
     If Windows shows "Windows protected your PC", click **More info** → **Run anyway**.
   - **Mac / Linux:** open a terminal in the unzipped folder and run `bash start.sh`.
3. The first start sets everything up and takes a few minutes. After that, your browser opens the login page.
   If it doesn't, open <http://localhost:8503> yourself.
4. **Keep the black window open while you play.** Close it to stop the games.

Your guesses are saved on your computer and appear in your later games, together with the guesses of earlier players
that come bundled with the download.

### If something goes wrong

- **"These ports are already in use":** the games are probably still running in another window. Close it and start
  again. Otherwise another program uses one of the ports 8000, 8501–8505, 5500 or 8124.
- **A game shows an error:** the files in the `logs` folder say what happened. Please send them to us.
- **Start from scratch:** delete `henri-minigames/backend/test.db` to remove your own guesses (the bundled ones come
  back on the next start), or delete the hidden `.venv` folder to reinstall the packages.


