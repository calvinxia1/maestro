import os

import psycopg2
from dotenv import load_dotenv

load_dotenv()

connection = psycopg2.connect( host=os.environ["db_host"],
    user=os.environ["db_user"],
    password=os.environ["db_pass"])
print("Connected to the database successfully!")

cursor = connection.cursor()
cursor.execute("SELECT version();")
db_version = cursor.fetchone()
print(db_version)

cursor.close()
