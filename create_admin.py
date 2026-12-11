from werkzeug.security import generate_password_hash
from db import get_db_connection

print("=== Create Admin Account ===")

name = input("Enter Admin Name: ")
email = input("Enter Admin Email: ")
password = input("Create Admin Password: ")

password_hash = generate_password_hash(password)

connection = get_db_connection()
cursor = connection.cursor()

try:
    cursor.execute(
        """
        INSERT INTO users (name, email, password_hash, role)
        VALUES (%s, %s, %s, 'admin')
        """,
        (name, email, password_hash)
    )

    connection.commit()
    print("Admin account created successfully!")

except Exception as e:
    connection.rollback()
    print("Error:", e)

finally:
    cursor.close()
    connection.close()