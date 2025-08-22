from shop import create_app, db
from shop.models import User
import os

app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
