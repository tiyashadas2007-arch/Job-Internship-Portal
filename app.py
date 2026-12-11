from flask import (
    Flask, render_template, request, redirect,
    session, flash, send_from_directory
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from db import get_db_connection
import os

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf", "docx"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )
 
# VIEW / DOWNLOAD STUDENT RESUME
@app.route("/uploads/<filename>")
def uploaded_file(filename):

    if "user_id" not in session or session.get("role") != "recruiter":
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT applications.id
        FROM applications
        JOIN jobs ON applications.job_id = jobs.id
        JOIN student_profiles
        ON applications.student_id = student_profiles.user_id
        WHERE student_profiles.resume_filename = %s
        AND jobs.recruiter_id = %s
    """, (filename, session["user_id"]))

    result = cursor.fetchone()

    cursor.close()
    connection.close()

    if not result:
        return "Access denied", 403

    from flask import send_from_directory

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        filename,
        as_attachment=False
    )





# HOME PAGE
@app.route("/")
def home():
    return render_template("index.html")


# REGISTER
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "")

        if not name or not email or not password:
            flash("Please fill in all required fields.")
            return redirect("/register")

        if role not in ("student", "recruiter"):
            flash("Please select a valid account type.")
            return redirect("/register")

        if len(password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect("/register")

        password_hash = generate_password_hash(password)

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO users
                (name, email, password_hash, role)
                VALUES (%s, %s, %s, %s)
            """, (name, email, password_hash, role))

            user_id = cursor.lastrowid

            if role == "student":

                cursor.execute("""
                    INSERT INTO student_profiles (user_id)
                    VALUES (%s)
                """, (user_id,))

            else:

                cursor.execute("""
                    INSERT INTO recruiter_profiles (user_id)
                    VALUES (%s)
                """, (user_id,))

            connection.commit()

            flash("Registration successful! Please log in.")
            return redirect("/login")

        except Exception as e:

            if connection:
                connection.rollback()

            print("REGISTRATION ERROR:", repr(e))

            flash(
                "Registration failed. Check CMD for the error. "
                "The email may already be registered."
            )

            return redirect("/register")

        finally:

            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return render_template("register.html")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"].strip().lower()
        password = request.form["password"]

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM users WHERE email = %s",
            (email,)
        )

        user = cursor.fetchone()

        cursor.close()
        connection.close()

        if user and check_password_hash(
            user["password_hash"], password
        ):

            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]

            return redirect("/dashboard")

        flash("Invalid email or password.")

    return render_template("login.html")


# STUDENT PROFILE
@app.route("/profile", methods=["GET", "POST"])
def profile():

    if "user_id" not in session or session.get("role") != "student":
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":

        phone = request.form["phone"]
        education = request.form["education"]
        skills = request.form["skills"]

        resume_filename = None

        if "resume" in request.files:

            file = request.files["resume"]

            if file and file.filename != "":

                if allowed_file(file.filename):

                    filename = secure_filename(file.filename)
                    filename = f'{session["user_id"]}_{filename}'

                    file.save(
                        os.path.join(
                            app.config["UPLOAD_FOLDER"],
                            filename
                        )
                    )

                    resume_filename = filename

                else:
                    flash("Only PDF and DOCX files are allowed.")

        if resume_filename:

            cursor.execute("""
                UPDATE student_profiles
                SET phone=%s,
                    education=%s,
                    skills=%s,
                    resume_filename=%s
                WHERE user_id=%s
            """, (
                phone,
                education,
                skills,
                resume_filename,
                session["user_id"]
            ))

        else:

            cursor.execute("""
                UPDATE student_profiles
                SET phone=%s,
                    education=%s,
                    skills=%s
                WHERE user_id=%s
            """, (
                phone,
                education,
                skills,
                session["user_id"]
            ))

        connection.commit()
        flash("Profile updated successfully!")

    cursor.execute("""
        SELECT * FROM student_profiles
        WHERE user_id=%s
    """, (session["user_id"],))

    student = cursor.fetchone()

    cursor.close()
    connection.close()

    return render_template("profile.html", student=student)


# RECRUITER COMPANY PROFILE
@app.route("/recruiter-profile", methods=["GET", "POST"])
def recruiter_profile():

    if "user_id" not in session or session.get("role") != "recruiter":
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":

        company_name = request.form["company_name"]
        company_website = request.form["company_website"]
        company_description = request.form["company_description"]

        cursor.execute("""
            SELECT id FROM recruiter_profiles
            WHERE user_id=%s
        """, (session["user_id"],))

        existing = cursor.fetchone()

        if existing:

            cursor.execute("""
                UPDATE recruiter_profiles
                SET company_name=%s,
                    company_website=%s,
                    company_description=%s
                WHERE user_id=%s
            """, (
                company_name,
                company_website,
                company_description,
                session["user_id"]
            ))

        else:

            cursor.execute("""
                INSERT INTO recruiter_profiles
                (user_id, company_name, company_website,
                 company_description)
                VALUES (%s, %s, %s, %s)
            """, (
                session["user_id"],
                company_name,
                company_website,
                company_description
            ))

        connection.commit()
        flash("Company profile saved successfully!")

    cursor.execute("""
        SELECT * FROM recruiter_profiles
        WHERE user_id=%s
    """, (session["user_id"],))

    company = cursor.fetchone()

    cursor.close()
    connection.close()

    return render_template(
        "recruiter_profile.html",
        company=company
    )

# JOB SEARCH
@app.route("/jobs")
def jobs():

    if "user_id" not in session:
        return redirect("/login")

    search = request.args.get("search", "")
    job_type = request.args.get("job_type", "")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    query = """
        SELECT jobs.*, recruiter_profiles.company_name
        FROM jobs
        JOIN recruiter_profiles
        ON jobs.recruiter_id = recruiter_profiles.user_id
        WHERE jobs.status = 'Active'
    """

    values = []

    if search:

        query += """
            AND (
                jobs.title LIKE %s
                OR jobs.skills_required LIKE %s
                OR jobs.location LIKE %s
            )
        """

        search_value = "%" + search + "%"

        values.extend([
            search_value,
            search_value,
            search_value
        ])

    if job_type:
        query += " AND jobs.job_type = %s"
        values.append(job_type)

    query += " ORDER BY jobs.created_at DESC"

    cursor.execute(query, tuple(values))

    all_jobs = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template("jobs.html", jobs=all_jobs)


# JOB DETAILS
@app.route("/job/<int:job_id>")
def job_details(job_id):

    if "user_id" not in session:
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT jobs.*, recruiter_profiles.company_name
        FROM jobs
        JOIN recruiter_profiles
        ON jobs.recruiter_id = recruiter_profiles.user_id
        WHERE jobs.id=%s
    """, (job_id,))

    job = cursor.fetchone()

    cursor.close()
    connection.close()

    if not job:
        return "Job not found", 404

    return render_template("job_details.html", job=job)


# APPLY FOR JOB
@app.route("/apply/<int:job_id>", methods=["POST"])
def apply_job(job_id):

    if "user_id" not in session or session.get("role") != "student":
        return redirect("/login")

    connection = None
    cursor = None

    try:

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT id
            FROM jobs
            WHERE id=%s
            AND status='Active'
            AND (deadline IS NULL OR deadline >= CURDATE())
        """, (job_id,))

        if not cursor.fetchone():

            flash("This opportunity is not available.")
            return redirect("/jobs")

        cursor.execute("""
            SELECT resume_filename
            FROM student_profiles
            WHERE user_id=%s
        """, (session["user_id"],))

        result = cursor.fetchone()
        resume_filename = result[0] if result else None

        cursor.execute("""
            INSERT INTO applications
            (job_id, student_id, resume_filename)
            VALUES (%s, %s, %s)
        """, (
            job_id,
            session["user_id"],
            resume_filename
        ))

        connection.commit()
        flash("Application submitted successfully!")

    except Exception as e:

        if connection:
            connection.rollback()

        print("APPLICATION ERROR:", repr(e))

        flash("Application could not be submitted. You may have already applied.")

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()

    return redirect("/my-applications")


# SAVED JOBS - VIEW
@app.route("/saved-jobs")
def saved_jobs():

    if "user_id" not in session or session.get("role") != "student":
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT jobs.*, recruiter_profiles.company_name
        FROM saved_jobs
        JOIN jobs ON saved_jobs.job_id = jobs.id
        JOIN recruiter_profiles
        ON jobs.recruiter_id = recruiter_profiles.user_id
        WHERE saved_jobs.student_id=%s
        ORDER BY saved_jobs.saved_at DESC
    """, (session["user_id"],))

    jobs = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template("saved_jobs.html", jobs=jobs)


# SAVED JOBS - ADD
@app.route("/save-job/<int:job_id>", methods=["POST"])
def save_job(job_id):

    if "user_id" not in session or session.get("role") != "student":
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        cursor.execute("""
            SELECT id FROM jobs
            WHERE id=%s AND status='Active'
        """, (job_id,))

        if not cursor.fetchone():

            flash("This opportunity is not available.")

        else:

            cursor.execute("""
                INSERT INTO saved_jobs (student_id, job_id)
                VALUES (%s, %s)
            """, (session["user_id"], job_id))

            connection.commit()
            flash("Job saved successfully!")

    except Exception as e:

        connection.rollback()
        print("SAVE JOB ERROR:", repr(e))
        flash("This job may already be saved.")

    finally:

        cursor.close()
        connection.close()

    return redirect("/jobs")


# SAVED JOBS - REMOVE
@app.route("/remove-saved-job/<int:job_id>", methods=["POST"])
def remove_saved_job(job_id):

    if "user_id" not in session or session.get("role") != "student":
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("""
        DELETE FROM saved_jobs
        WHERE student_id=%s AND job_id=%s
    """, (session["user_id"], job_id))

    connection.commit()

    cursor.close()
    connection.close()

    flash("Job removed from saved jobs.")

    return redirect("/saved-jobs")


# MY APPLICATIONS
@app.route("/my-applications")
def my_applications():

    if "user_id" not in session or session.get("role") != "student":
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT applications.*,
               jobs.title AS job_title,
               jobs.job_type,
               jobs.location,
               recruiter_profiles.company_name
        FROM applications
        JOIN jobs ON applications.job_id = jobs.id
        JOIN recruiter_profiles
        ON jobs.recruiter_id = recruiter_profiles.user_id
        WHERE applications.student_id=%s
        ORDER BY applications.applied_at DESC
    """, (session["user_id"],))

    applications = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "applications.html",
        applications=applications
    )

# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

# RECRUITER - POST NEW JOB
@app.route("/post-job", methods=["GET", "POST"])
def post_job():

    if "user_id" not in session or session.get("role") != "recruiter":
        return redirect("/login")

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        job_type = request.form.get("job_type", "")
        description = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()
        salary = request.form.get("salary", "").strip()
        skills_required = request.form.get("skills_required", "").strip()
        deadline = request.form.get("deadline") or None

        if not title or job_type not in ("Job", "Internship") or not description:
            flash("Please fill in all required fields.")
            return redirect("/post-job")

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            cursor.execute("""
                INSERT INTO jobs
                (recruiter_id, title, job_type, description,
                 location, salary, skills_required, deadline, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Active')
            """, (
                session["user_id"],
                title,
                job_type,
                description,
                location,
                salary,
                skills_required,
                deadline
            ))

            connection.commit()
            flash("Opportunity posted successfully!")
            return redirect("/my-jobs")

        except Exception as e:
            connection.rollback()
            print("POST JOB ERROR:", repr(e))
            flash("Could not post the opportunity.")

        finally:
            cursor.close()
            connection.close()

    return render_template("post_job.html")

# RECRUITER - MY JOBS
@app.route("/my-jobs")
def my_jobs():

    if "user_id" not in session or session.get("role") != "recruiter":
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM jobs
        WHERE recruiter_id = %s
        ORDER BY created_at DESC
    """, (session["user_id"],))

    jobs = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template("my_jobs.html", jobs=jobs)

# RECRUITER - VIEW APPLICATIONS
@app.route("/recruiter-applications")
def recruiter_applications():

    if "user_id" not in session or session.get("role") != "recruiter":
        return redirect("/login")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT applications.*,
               jobs.title AS job_title,
               jobs.job_type AS job_type,
               users.name AS student_name,
               users.email AS student_email,
               student_profiles.resume_filename AS resume_filename
        FROM applications
        JOIN jobs ON applications.job_id = jobs.id
        JOIN users ON applications.student_id = users.id
        JOIN student_profiles
        ON applications.student_id = student_profiles.user_id
        WHERE jobs.recruiter_id = %s
        ORDER BY applications.applied_at DESC
    """, (session["user_id"],))

    applications = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "recruiter_applications.html",
         applications=applications
    )

# RECRUITER - UPDATE APPLICATION STATUS
@app.route("/update-application/<int:application_id>/<status>", methods=["POST"])
def update_application_status(application_id, status):

    if "user_id" not in session or session.get("role") != "recruiter":
        return redirect("/login")

    if status not in ("Accepted", "Rejected"):
        return "Invalid status", 400

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE applications
        JOIN jobs ON applications.job_id = jobs.id
        SET applications.status = %s
        WHERE applications.id = %s
        AND jobs.recruiter_id = %s
    """, (status, application_id, session["user_id"]))

    connection.commit()
    cursor.close()
    connection.close()

    flash("Application status updated successfully!")
    return redirect("/recruiter-applications")

# STUDENT DASHBOARD
@app.route("/dashboard")
def student_dashboard():

    if "user_id" not in session:
        return redirect("/login")

    if session.get("role") == "student":

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT status, COUNT(*) AS total
            FROM applications
            WHERE student_id = %s
            GROUP BY status
        """, (session["user_id"],))

        results = cursor.fetchall()

        cursor.close()
        connection.close()

        status_counts = {
            "Pending": 0,
            "Accepted": 0,
            "Rejected": 0
        }

        for row in results:
            status_counts[row["status"]] = row["total"]

        return render_template(
            "student_dashboard.html",
            status_counts=status_counts
        )

    elif session.get("role") == "recruiter":
        return redirect("/recruiter-dashboard")

    return redirect("/login")


# RECRUITER DASHBOARD
@app.route("/recruiter-dashboard")
def recruiter_dashboard():

    if "user_id" not in session or session.get("role") != "recruiter":
        return redirect("/login")

    return render_template("recruiter_dashboard.html")


if __name__ == "__main__":
    app.run(debug=True)
