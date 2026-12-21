from flask import Blueprint, g, jsonify, request

from . import db, error
from .auth import authenticated

bugs = Blueprint("bugs", __name__, url_prefix="/bugs")
LIMITS = {"title": 150, "build": 80, "steps": 4000, "expected": 2000, "actual": 2000}


class Bug(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True, nullable=False)
    owner = db.relationship("User", backref="reports")
    title = db.Column(db.String(150), nullable=False)
    build = db.Column(db.String(80), nullable=False)
    steps = db.Column(db.Text, nullable=False)
    expected = db.Column(db.Text, nullable=False)
    actual = db.Column(db.Text, nullable=False)

    def public(self):
        return dict(id=self.id, owner_id=self.owner_id,
                    **{key: getattr(self, key) for key in LIMITS})


def save(report, status):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != set(LIMITS):
        return error(400, "Required fields only: " + ", ".join(LIMITS))
    for key, limit in LIMITS.items():
        value = data[key]
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or "\x00" in value:
            return error(400, f"{key} must contain 1 to {limit} characters")
        setattr(report, key, value.strip())
    db.session.add(report)
    db.session.commit()
    return jsonify(report.public()), status


def positive(value, maximum):
    return (value.isascii() and value.isdigit() and len(value) <= 10
            and 0 < int(value) <= maximum)


@bugs.route("", methods=["GET", "POST"])
@authenticated
def collection():
    if request.method == "POST":
        return save(Bug(owner_id=g.user.id), 201)
    page = request.args.get("page", "1")
    size = request.args.get("per_page", "20")
    if not positive(page, 1000000) or not positive(size, 100):
        return error(400, "Invalid page or per_page")
    query = db.select(Bug).filter_by(owner_id=g.user.id).order_by(Bug.id.desc())
    results = db.paginate(query, page=int(page), per_page=int(size), error_out=False)
    return jsonify(items=[item.public() for item in results.items],
                   page=results.page, per_page=results.per_page, total=results.total)


@bugs.route("/<report_id>", methods=["GET", "PUT", "DELETE"])
@authenticated
def detail(report_id):
    if not positive(report_id, 2147483647):
        return error(400, "Invalid report ID")
    report = db.session.get(Bug, int(report_id))
    if report is None:
        return error(404, "Report not found")
    if report.owner_id != g.user.id:
        return error(403, "Only the owner can access this report")
    if request.method == "PUT":
        return save(report, 200)
    if request.method == "DELETE":
        db.session.delete(report)
        db.session.commit()
        return "", 204
    return jsonify(report.public())
