"""Everything about the MySQL database: connection, tables, views, triggers, procedures."""
import json
import time
import mysql.connector
from werkzeug.security import generate_password_hash
from config import ADMIN_EMAIL, ADMIN_PASSWORD, DB_CONFIG, DB_NAME, TIME_ZONE


def connect(tries, **options):
    """Connect to MySQL. An online database may need a few seconds to wake up, so try again."""
    for attempt in range(1, tries + 1):
        try:
            return mysql.connector.connect(connection_timeout=10, time_zone=TIME_ZONE, **DB_CONFIG, **options)
        except (mysql.connector.InterfaceError, mysql.connector.OperationalError, mysql.connector.DatabaseError) as e:
            # 1045 = wrong password, 1049 = no such database: waiting will not help
            if attempt == tries or e.errno in (1045, 1049):
                raise
            print(f"Waiting for the database (try {attempt} of {tries})")
            time.sleep(3)


def get_db(user_id=None):
    """Open a connection. user_id tells the triggers who is making the change."""
    conn = connect(4, database=DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SET @app_user_id = %s", (user_id,))
    cursor.close()
    return conn


def query(sql, params=(), one=False):
    """Run a SELECT and return rows as dictionaries."""
    conn = get_db()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        cursor.close()
    finally:
        conn.close()
    if one:
        return rows[0] if rows else None
    return rows


def execute(sql, params=(), user_id=None):
    """Run one INSERT / UPDATE / DELETE. Returns (new id, number of changed rows)."""
    conn = get_db(user_id)
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        conn.commit()
        result = cursor.lastrowid, cursor.rowcount
        cursor.close()
    finally:
        conn.close()
    return result


def call_procedure(name, params=(), user_id=None):
    """Run a stored procedure and return the rows it selects."""
    conn = get_db(user_id)
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.callproc(name, params)
        rows = []
        for result in cursor.stored_results():
            rows.extend(result.fetchall())
        conn.commit()
        cursor.close()
    finally:
        conn.close()
    return rows


# ---------------------------------------------------------------- TABLES
TABLES = [
    """CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        full_name VARCHAR(100) NOT NULL,
        email VARCHAR(255) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NULL,
        role ENUM('user','admin') NOT NULL DEFAULT 'user',
        status ENUM('active','blocked') NOT NULL DEFAULT 'active',
        major VARCHAR(100) NULL,
        degree_level VARCHAR(50) NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS interviews (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        major VARCHAR(255),
        degree_level VARCHAR(255),
        difficulty VARCHAR(50),
        score DOUBLE NOT NULL DEFAULT 0,
        total_questions INT,
        datetime DATETIME,
        status ENUM('in_progress','completed','cheated') NOT NULL DEFAULT 'in_progress',
        started_at DATETIME NULL,
        completed_at DATETIME NULL,
        ai_feedback TEXT NULL,
        strengths TEXT NULL,
        weaknesses TEXT NULL,
        CONSTRAINT fk_interviews_user FOREIGN KEY (user_id) REFERENCES users(id)
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS questions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        interview_id INT,
        question_text TEXT,
        answer TEXT,
        user_answer TEXT,
        points DOUBLE,
        status ENUM('pending','answered','skipped') NOT NULL DEFAULT 'pending',
        feedback TEXT NULL,
        CONSTRAINT chk_points CHECK (points BETWEEN 0 AND 1),
        FOREIGN KEY(interview_id) REFERENCES interviews(id)
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS chatlog (
        id INT AUTO_INCREMENT PRIMARY KEY,
        interview_id INT,
        sender VARCHAR(255),
        text TEXT,
        is_user TINYINT,
        timestamp DATETIME,
        FOREIGN KEY(interview_id) REFERENCES interviews(id)
    ) ENGINE=InnoDB""",
    # Resources Gemini suggested for one interview
    """CREATE TABLE IF NOT EXISTS interview_resources (
        id INT AUTO_INCREMENT PRIMARY KEY,
        interview_id INT NOT NULL,
        title VARCHAR(255) NOT NULL,
        url VARCHAR(1000) NOT NULL,
        description VARCHAR(500) NULL,
        FOREIGN KEY (interview_id) REFERENCES interviews(id)
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS categories (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(100) NOT NULL UNIQUE
    ) ENGINE=InnoDB""",
    # Study resources managed by the admin
    """CREATE TABLE IF NOT EXISTS resources (
        id INT AUTO_INCREMENT PRIMARY KEY,
        category_id INT NOT NULL,
        title VARCHAR(255) NOT NULL,
        url VARCHAR(1000) NOT NULL,
        description VARCHAR(500) NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (category_id) REFERENCES categories(id)
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS feedback (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        rating INT NOT NULL,
        comment VARCHAR(1000) NOT NULL,
        status ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT chk_rating CHECK (rating BETWEEN 1 AND 5),
        FOREIGN KEY (user_id) REFERENCES users(id)
    ) ENGINE=InnoDB""",
    # Filled only by triggers
    """CREATE TABLE IF NOT EXISTS system_logs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NULL,
        action VARCHAR(50) NOT NULL,
        details VARCHAR(500) NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
    ) ENGINE=InnoDB""",
]

# ---------------------------------------------------------------- FUNCTION
FUNCTION = """CREATE FUNCTION fn_performance_level(p_percent DOUBLE)
    RETURNS VARCHAR(20) DETERMINISTIC
    BEGIN
        IF p_percent IS NULL THEN RETURN 'Not rated';
        ELSEIF p_percent >= 80 THEN RETURN 'Excellent';
        ELSEIF p_percent >= 60 THEN RETURN 'Good';
        ELSEIF p_percent >= 40 THEN RETURN 'Average';
        ELSE RETURN 'Needs practice';
        END IF;
    END"""

# ---------------------------------------------------------------- VIEWS
VIEWS = [
    """CREATE OR REPLACE VIEW v_interview_details AS
        SELECT i.id, i.user_id, u.full_name, u.email, i.major, i.degree_level, i.difficulty,
               ROUND(i.score, 2) AS score, i.total_questions,
               ROUND(i.score / NULLIF(i.total_questions, 0) * 100, 1) AS percentage,
               fn_performance_level(i.score / NULLIF(i.total_questions, 0) * 100) AS performance_level,
               i.status, i.datetime
        FROM interviews i
        INNER JOIN users u ON u.id = i.user_id""",
    """CREATE OR REPLACE VIEW v_user_performance AS
        SELECT u.id AS user_id, u.full_name, u.email, u.role, u.status, u.created_at,
               COUNT(i.id) AS total_interviews,
               ROUND(AVG(i.score / NULLIF(i.total_questions, 0) * 100), 1) AS average_percentage,
               ROUND(MAX(i.score / NULLIF(i.total_questions, 0) * 100), 1) AS best_percentage
        FROM users u
        LEFT JOIN interviews i ON i.user_id = u.id AND i.status <> 'in_progress'
        GROUP BY u.id, u.full_name, u.email, u.role, u.status, u.created_at""",
    """CREATE OR REPLACE VIEW v_public_feedback AS
        SELECT f.id, u.full_name, f.rating, f.comment, f.created_at
        FROM feedback f
        INNER JOIN users u ON u.id = f.user_id
        WHERE f.status = 'approved'""",
]

# ---------------------------------------------------------------- TRIGGERS
TRIGGERS = {
    # Keeps the interview score equal to the sum of its question points
    "trg_questions_after_update": """AFTER UPDATE ON questions FOR EACH ROW
        BEGIN
            IF NOT (NEW.points <=> OLD.points) THEN
                UPDATE interviews
                SET score = (SELECT COALESCE(SUM(points), 0) FROM questions WHERE interview_id = NEW.interview_id)
                WHERE id = NEW.interview_id;
            END IF;
        END""",
    "trg_users_after_insert": """AFTER INSERT ON users FOR EACH ROW
        INSERT INTO system_logs (user_id, action, details)
        VALUES (NEW.id, 'USER_CREATED', CONCAT('Account created: ', NEW.full_name))""",
    "trg_users_after_update": """AFTER UPDATE ON users FOR EACH ROW
        BEGIN
            IF NEW.status <> OLD.status THEN
                INSERT INTO system_logs (user_id, action, details)
                VALUES (@app_user_id, 'USER_STATUS', CONCAT(NEW.full_name, ' changed from ', OLD.status, ' to ', NEW.status));
            END IF;
        END""",
    "trg_interviews_after_update": """AFTER UPDATE ON interviews FOR EACH ROW
        BEGIN
            IF NEW.status <> OLD.status THEN
                INSERT INTO system_logs (user_id, action, details)
                VALUES (NEW.user_id, 'INTERVIEW_ENDED', CONCAT('Interview #', NEW.id, ' ended as ', NEW.status));
            END IF;
        END""",
    "trg_interviews_after_delete": """AFTER DELETE ON interviews FOR EACH ROW
        INSERT INTO system_logs (user_id, action, details)
        VALUES (@app_user_id, 'INTERVIEW_DELETED', CONCAT('Interview #', OLD.id, ' deleted'))""",
    "trg_feedback_after_update": """AFTER UPDATE ON feedback FOR EACH ROW
        BEGIN
            IF NEW.status <> OLD.status THEN
                INSERT INTO system_logs (user_id, action, details)
                VALUES (@app_user_id, 'FEEDBACK_STATUS', CONCAT('Feedback #', NEW.id, ' marked ', NEW.status));
            END IF;
        END""",
    "trg_resources_after_insert": """AFTER INSERT ON resources FOR EACH ROW
        INSERT INTO system_logs (user_id, action, details)
        VALUES (@app_user_id, 'RESOURCE_ADDED', LEFT(CONCAT('Added: ', NEW.title), 500))""",
    "trg_resources_after_delete": """AFTER DELETE ON resources FOR EACH ROW
        INSERT INTO system_logs (user_id, action, details)
        VALUES (@app_user_id, 'RESOURCE_DELETED', LEFT(CONCAT('Deleted: ', OLD.title), 500))""",
}

# ---------------------------------------------------------------- STORED PROCEDURES
PROCEDURES = {
    "sp_dashboard_stats": """()
        BEGIN
            SELECT
                (SELECT COUNT(*) FROM users WHERE role = 'user') AS total_users,
                (SELECT COUNT(*) FROM users WHERE status = 'blocked') AS blocked_users,
                (SELECT COUNT(*) FROM interviews) AS total_interviews,
                (SELECT COUNT(*) FROM interviews WHERE status = 'cheated') AS cheated_interviews,
                (SELECT ROUND(AVG(percentage), 1) FROM v_interview_details WHERE status <> 'in_progress') AS average_percentage,
                (SELECT COUNT(*) FROM feedback WHERE status = 'pending') AS pending_feedback;
        END""",
    # Blocks or unblocks a user, but never an admin
    "sp_set_user_status": """(IN p_user_id INT, IN p_status VARCHAR(20))
        BEGIN
            DECLARE v_role VARCHAR(20);
            SELECT role INTO v_role FROM users WHERE id = p_user_id;
            IF v_role IS NULL THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'User not found';
            ELSEIF v_role = 'admin' THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Admin accounts cannot be blocked';
            END IF;
            UPDATE users SET status = p_status WHERE id = p_user_id;
        END""",
    # Deletes an interview with all its child rows in one transaction
    "sp_delete_interview": """(IN p_interview_id INT)
        BEGIN
            DECLARE EXIT HANDLER FOR SQLEXCEPTION
            BEGIN
                ROLLBACK;
                RESIGNAL;
            END;
            IF NOT EXISTS (SELECT 1 FROM interviews WHERE id = p_interview_id) THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Interview not found';
            END IF;
            START TRANSACTION;
            DELETE FROM chatlog WHERE interview_id = p_interview_id;
            DELETE FROM interview_resources WHERE interview_id = p_interview_id;
            DELETE FROM questions WHERE interview_id = p_interview_id;
            DELETE FROM interviews WHERE id = p_interview_id;
            COMMIT;
        END""",
}

STARTER_RESOURCES = {
    "Programming": [("Python Tutorial", "https://docs.python.org/3/tutorial/", "Official Python tutorial")],
    "Web Development": [("MDN Web Docs", "https://developer.mozilla.org/", "Reference for HTML, CSS and JavaScript")],
    "Databases": [("MySQL Tutorial", "https://dev.mysql.com/doc/refman/8.0/en/tutorial.html", "Official MySQL tutorial")],
    "Artificial Intelligence": [("scikit-learn User Guide", "https://scikit-learn.org/stable/user_guide.html", "Machine learning concepts with examples")],
    "Cyber Security": [("OWASP Top Ten", "https://owasp.org/www-project-top-ten/", "The most common web security risks")],
}


def columns_of(cursor, table):
    cursor.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s",
                   (DB_NAME, table))
    return {row[0].lower() for row in cursor.fetchall()}


def upgrade_old_tables(conn, cursor):
    """Bring tables from the first version of Interviewy up to date without losing records."""
    old = columns_of(cursor, "questions")
    if "status" not in old:
        cursor.execute("ALTER TABLE questions ADD status ENUM('pending','answered','skipped') NOT NULL DEFAULT 'pending'")
        cursor.execute("UPDATE questions SET status = IF(COALESCE(user_answer, '') = '', 'skipped', 'answered')")
        conn.commit()
    if "feedback" not in old:
        cursor.execute("ALTER TABLE questions ADD feedback TEXT NULL")
        cursor.execute("UPDATE questions SET points = LEAST(1, GREATEST(0, COALESCE(points, 0)))")
        conn.commit()
        cursor.execute("ALTER TABLE questions ADD CONSTRAINT chk_points CHECK (points BETWEEN 0 AND 1)")

    old = columns_of(cursor, "interviews")
    if "status" not in old:
        cursor.execute("""ALTER TABLE interviews
            ADD status ENUM('in_progress','completed','cheated') NOT NULL DEFAULT 'in_progress',
            ADD started_at DATETIME NULL, ADD completed_at DATETIME NULL,
            ADD ai_feedback TEXT NULL, ADD strengths TEXT NULL, ADD weaknesses TEXT NULL""")
        cursor.execute("UPDATE interviews SET status = 'completed'")
        conn.commit()
    if "user_id" not in old:
        cursor.execute("ALTER TABLE interviews ADD user_id INT NULL AFTER id")
    # Normalization: name and email were repeated in every interview, now they live once in users
    if "email" in old:
        cursor.execute("SELECT id, name, email FROM interviews")
        rows = cursor.fetchall()
        with open("old_interviews_backup.json", "w", encoding="utf-8") as f:
            json.dump([{"id": r[0], "name": r[1], "email": r[2]} for r in rows], f, indent=2, ensure_ascii=False)
        for interview_id, name, email in rows:
            email = (email or "").strip().lower() or "unknown@interviewy.local"
            name = ((name or "").strip() or "Unknown")[:100]
            cursor.execute("INSERT IGNORE INTO users (full_name, email) VALUES (%s, %s)", (name, email))
            cursor.execute("UPDATE interviews SET user_id = (SELECT id FROM users WHERE email = %s) WHERE id = %s",
                           (email, interview_id))
        conn.commit()
        cursor.execute("ALTER TABLE interviews MODIFY user_id INT NOT NULL, "
                       "ADD CONSTRAINT fk_interviews_user FOREIGN KEY (user_id) REFERENCES users(id), "
                       "DROP COLUMN name, DROP COLUMN email")


def db_setup():
    conn = connect(15)
    cursor = conn.cursor()
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
    cursor.execute(f"USE {DB_NAME}")
    for name in TRIGGERS:
        cursor.execute(f"DROP TRIGGER IF EXISTS {name}")
    for sql in TABLES:
        cursor.execute(sql)
    upgrade_old_tables(conn, cursor)
    cursor.execute("DROP FUNCTION IF EXISTS fn_performance_level")
    cursor.execute(FUNCTION)
    for sql in VIEWS:
        cursor.execute(sql)
    for name, body in PROCEDURES.items():
        cursor.execute(f"DROP PROCEDURE IF EXISTS {name}")
        cursor.execute(f"CREATE PROCEDURE {name} {body}")
    cursor.execute("SELECT COUNT(*) FROM categories")
    if cursor.fetchone()[0] == 0:
        for category, items in STARTER_RESOURCES.items():
            cursor.execute("INSERT INTO categories (name) VALUES (%s)", (category,))
            category_id = cursor.lastrowid
            for title, url, description in items:
                cursor.execute("INSERT INTO resources (category_id, title, url, description) VALUES (%s, %s, %s, %s)",
                               (category_id, title, url, description))
    for name, body in TRIGGERS.items():
        cursor.execute(f"CREATE TRIGGER {name} {body}")
    # On the live website the admin account comes from the platform's variables
    if ADMIN_EMAIL and len(ADMIN_PASSWORD) >= 8:
        cursor.execute("SELECT id FROM users WHERE role='admin' OR email=%s LIMIT 1", (ADMIN_EMAIL,))
        if not cursor.fetchone():
            cursor.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', %s, %s, 'admin')",
                           (ADMIN_EMAIL, generate_password_hash(ADMIN_PASSWORD, method='pbkdf2:sha256')))
    conn.commit()
    cursor.close()
    conn.close()
