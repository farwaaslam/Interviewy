"""Admin modules: dashboard, users, interviews, study resources, feedback, system logs."""
import mysql.connector
from flask import Blueprint, jsonify, request
from auth import admin_required, get_data, text_value
from database import call_procedure, execute, query

admin_routes = Blueprint('admin', __name__, url_prefix='/api/admin')


def like(value):
    return f"%{value.strip()}%"


def procedure_reply(name, params, admin_id, message):
    """Run a procedure and show its own error message if it refuses."""
    try:
        call_procedure(name, params, admin_id)
    except mysql.connector.Error as e:
        if e.sqlstate == '45000':
            return jsonify({"error": e.msg}), 400
        raise
    return jsonify({"message": message})


@admin_routes.route('/stats', methods=['GET'])
@admin_required
def stats(admin):
    return jsonify({
        "stats": call_procedure('sp_dashboard_stats')[0],
        "by_difficulty": query("SELECT difficulty AS label, ROUND(AVG(percentage), 1) AS value, COUNT(*) AS total "
                               "FROM v_interview_details WHERE status <> 'in_progress' GROUP BY difficulty "
                               "ORDER BY FIELD(difficulty, 'easy', 'medium', 'hard')"),
        "by_major": query("SELECT major AS label, COUNT(*) AS value FROM interviews "
                          "GROUP BY major ORDER BY value DESC, major LIMIT 5"),
        "top_users": query("SELECT full_name, total_interviews, average_percentage FROM v_user_performance "
                           "WHERE total_interviews > 0 ORDER BY average_percentage DESC LIMIT 5")
    })


@admin_routes.route('/users', methods=['GET'])
@admin_required
def users(admin):
    search = like(request.args.get('search', ''))
    return jsonify({"users": query("SELECT * FROM v_user_performance WHERE full_name LIKE %s OR email LIKE %s "
                                   "ORDER BY user_id DESC", (search, search))})


@admin_routes.route('/users/<int:user_id>/status', methods=['PUT'])
@admin_required
def set_user_status(admin, user_id):
    status = text_value(get_data(), 'status')
    if status not in ('active', 'blocked'):
        return jsonify({"error": "Invalid status."}), 400
    return procedure_reply('sp_set_user_status', (user_id, status), admin['id'], "User updated.")


@admin_routes.route('/interviews', methods=['GET'])
@admin_required
def interviews(admin):
    search = like(request.args.get('search', ''))
    sql = "SELECT * FROM v_interview_details WHERE (full_name LIKE %s OR email LIKE %s OR major LIKE %s)"
    params = [search, search, search]
    if request.args.get('status'):
        sql += " AND status=%s"
        params.append(request.args['status'])
    return jsonify({"interviews": query(sql + " ORDER BY id DESC", params)})


@admin_routes.route('/interviews/<int:interview_id>', methods=['DELETE'])
@admin_required
def delete_interview(admin, interview_id):
    return procedure_reply('sp_delete_interview', (interview_id,), admin['id'], "Interview deleted.")


def read_resource():
    data = get_data()
    title, url, description = text_value(data, 'title'), text_value(data, 'url'), text_value(data, 'description')
    category = query("SELECT id FROM categories WHERE id=%s", (str(data.get('category_id') or 0),), one=True)
    if not category:
        return None, "Please choose a category."
    if not 2 <= len(title) <= 255:
        return None, "Title must be 2 to 255 characters."
    if not url.startswith(('http://', 'https://')) or len(url) > 1000:
        return None, "Link must start with http:// or https://"
    if len(description) > 500:
        return None, "Description must be under 500 characters."
    return (category['id'], title, url, description), None


@admin_routes.route('/resources', methods=['POST'])
@admin_required
def add_resource(admin):
    values, error = read_resource()
    if error:
        return jsonify({"error": error}), 400
    execute("INSERT INTO resources (category_id, title, url, description) VALUES (%s, %s, %s, %s)", values, admin['id'])
    return jsonify({"message": "Resource added."})


@admin_routes.route('/resources/<int:resource_id>', methods=['PUT'])
@admin_required
def edit_resource(admin, resource_id):
    if not query("SELECT id FROM resources WHERE id=%s", (resource_id,), one=True):
        return jsonify({"error": "Resource not found."}), 404
    values, error = read_resource()
    if error:
        return jsonify({"error": error}), 400
    execute("UPDATE resources SET category_id=%s, title=%s, url=%s, description=%s WHERE id=%s",
            values + (resource_id,), admin['id'])
    return jsonify({"message": "Resource updated."})


@admin_routes.route('/resources/<int:resource_id>', methods=['DELETE'])
@admin_required
def delete_resource(admin, resource_id):
    _, changed = execute("DELETE FROM resources WHERE id=%s", (resource_id,), admin['id'])
    if not changed:
        return jsonify({"error": "Resource not found."}), 404
    return jsonify({"message": "Resource deleted."})


@admin_routes.route('/categories', methods=['POST'])
@admin_required
def add_category(admin):
    name = text_value(get_data(), 'name')
    if not 2 <= len(name) <= 100:
        return jsonify({"error": "Category name must be 2 to 100 characters."}), 400
    try:
        execute("INSERT INTO categories (name) VALUES (%s)", (name,))
    except mysql.connector.IntegrityError:
        return jsonify({"error": "This category already exists."}), 409
    return jsonify({"message": "Category added."})


@admin_routes.route('/feedback', methods=['GET'])
@admin_required
def all_feedback(admin):
    sql = ("SELECT f.id, f.rating, f.comment, f.status, f.created_at, u.full_name, u.email "
           "FROM feedback f INNER JOIN users u ON u.id = f.user_id")
    params = ()
    if request.args.get('status'):
        sql += " WHERE f.status=%s"
        params = (request.args['status'],)
    return jsonify({"feedback": query(sql + " ORDER BY f.id DESC", params)})


@admin_routes.route('/feedback/<int:feedback_id>/status', methods=['PUT'])
@admin_required
def set_feedback_status(admin, feedback_id):
    status = text_value(get_data(), 'status')
    if status not in ('approved', 'rejected'):
        return jsonify({"error": "Invalid status."}), 400
    if not query("SELECT id FROM feedback WHERE id=%s", (feedback_id,), one=True):
        return jsonify({"error": "Feedback not found."}), 404
    execute("UPDATE feedback SET status=%s WHERE id=%s", (status, feedback_id), admin['id'])
    return jsonify({"message": f"Feedback {status}."})


@admin_routes.route('/logs', methods=['GET'])
@admin_required
def logs(admin):
    sql = ("SELECT l.id, l.action, l.details, l.created_at, u.full_name FROM system_logs l "
           "LEFT JOIN users u ON u.id = l.user_id")
    params = ()
    if request.args.get('action'):
        sql += " WHERE l.action=%s"
        params = (request.args['action'],)
    return jsonify({
        "logs": query(sql + " ORDER BY l.id DESC LIMIT 200", params),
        "actions": [r['action'] for r in query("SELECT DISTINCT action FROM system_logs ORDER BY action")]
    })
