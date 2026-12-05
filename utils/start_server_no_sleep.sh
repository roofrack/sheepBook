# Rob if you run this command to start the server than it will prevent the laptop from
# going to sleep so you dont lose your connection.
# This works good. Once you  Ctr-c and kill server it will revert back to your laptop settings for sleep.
# If you dont need it then just start server with python app.py or whatever server youre using.

# use the debug one for developing
# FLASK_DEBUG=1 systemd-inhibit --what=handle-lid-switch --who="Flask App" --why="Running local server" python app.py

systemd-inhibit --what=handle-lid-switch --who="Flask App" --why="Running local server" python app.py
