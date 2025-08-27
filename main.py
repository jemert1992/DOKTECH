# Use streamlined app that loads the real dashboard
from main_streamlined import app

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
