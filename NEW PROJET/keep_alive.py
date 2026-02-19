from flask import Flask
from threading import Thread

app = Flask('')

app.route('/')
def home():
    return "Je suis e, ligne !"

def run():
    app.run(host='0.0.0', port=8080)

def keep_alive():
    t=Thread(target=run)
    t=t.start()