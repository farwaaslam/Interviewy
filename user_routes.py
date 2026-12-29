"""User modules: dashboard, interview history, study resources, feedback."""
from flask import Blueprint, jsonify, request
from auth import get_data, login_required, text_value
from database import execute, query

user_routes = Blueprint('user', __name__, url_prefix='/api')


@user_routes.route('/dashboard', methods=['GET'])
@login_required
def dashboard(user):
    stats = query("SELECT total_interviews, average_percentage, best_percentage, "
                  "fn_performance_level(average_percentage) AS performance_level "
                  "FROM v_user_performance WHERE user_id=%s", (user['id'],), one=True)
    by_difficulty = query("SELECT difficulty AS label, ROUND(AVG(percentage), 1) AS value, COUNT(*) AS total "
                          "FROM v_interview_details WHERE user_id=%s AND status <> 'in_progress' "
                          "GROUP BY difficulty ORDER BY FIELD(difficulty, 'easy', 'medium', 'hard')", (user['id'],))
    recent = query("SELECT * FROM v_interview_details WHERE user_id=%s ORDER BY datetime DESC, id DESC LIMIT 5",
                   (user['id'],))
    return jsonify({"stats": stats, "by_difficulty": by_difficulty, "recent": recent})


@user_routes.route('/my_interviews', methods=['GET'])
@login_required
def my_interviews(user):
    sql, params = "SELECT * FROM v_interview_details WHERE user_id=%s", [user['id']]
    if request.args.get('difficulty'):
        sql += " AND difficulty=%s"
        params.append(request.args['difficulty'])
    if request.args.get('search'):
        sql += " AND major LIKE %s"
        params.append(f"%{request.args['search'].strip().replace(' ', '_')}%")
    return jsonify({"interviews": query(sql + " ORDER BY datetime DESC, id DESC", params)})


@user_routes.route('/categories', methods=['GET'])
@login_required
def categories(user):
    return jsonify({"categories": query("SELECT c.id, c.name, COUNT(r.id) AS total FROM categories c "
                                        "LEFT JOIN resources r ON r.category_id = c.id "
                                        "GROUP BY c.id, c.name ORDER BY c.name")})


@user_routes.route('/resources', methods=['GET'])
@login_required
def resources(user):
    sql = ("SELECT r.id, r.title, r.url, r.description, r.category_id, c.name AS category FROM resources r "
           "INNER JOIN categories c ON c.id = r.category_id WHERE 1=1")
    params = []
    if request.args.get('category_id'):
        sql += " AND r.category_id=%s"
        params.append(request.args['category_id'])
    if request.args.get('search'):
        sql += " AND (r.title LIKE %s OR r.description LIKE %s)"
        params += [f"%{request.args['search'].strip()}%"] * 2
    return jsonify({"resources": query(sql + " ORDER BY c.name, r.title", params)})


@user_routes.route('/feedback', methods=['GET'])
@login_required
def my_feedback(user):
    return jsonify({"feedback": query("SELECT id, rating, comment, status, created_at FROM feedback "
                                      "WHERE user_id=%s ORDER BY id DESC", (user['id'],))})


@user_routes.route('/feedback', methods=['POST'])
@login_required
def add_feedback(user):
    data = get_data()
    rating, comment = data.get('rating'), text_value(data, 'comment')
    if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
        return jsonify({"error": "Please choose a rating from 1 to 5."}), 400
    if not 5 <= len(comment) <= 1000:
        return jsonify({"error": "Comment must be 5 to 1000 characters."}), 400
    execute("INSERT INTO feedback (user_id, rating, comment) VALUES (%s, %s, %s)", (user['id'], rating, comment))
    return jsonify({"message": "Thank you! An admin will review your feedback."})


@user_routes.route('/feedback/<int:feedback_id>', methods=['DELETE'])
@login_required
def delete_feedback(user, feedback_id):
    _, changed = execute("DELETE FROM feedback WHERE id=%s AND user_id=%s", (feedback_id, user['id']))
    if not changed:
        return jsonify({"error": "Feedback not found."}), 404
    return jsonify({"message": "Feedback deleted."})


# Shown on the landing page, so no login is needed
@user_routes.route('/public_feedback', methods=['GET'])
def public_feedback():
    return jsonify({"feedback": query("SELECT full_name, rating, comment FROM v_public_feedback ORDER BY id DESC LIMIT 3")})
