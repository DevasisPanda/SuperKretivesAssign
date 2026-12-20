"""Job advertisement and channel recommendations from an approved role."""

from __future__ import annotations

from .schemas import ApprovedRole

BOARDS = {
    "Wellfound": "https://wellfound.com/recruit/overview",
    "We Work Remotely": "https://weworkremotely.com/post-a-remote-job",
    "LinkedIn": "https://business.linkedin.com/talent-solutions/post-jobs",
    "Indeed": "https://www.indeed.com/hire",
}


def _recommendations(role: ApprovedRole) -> list[dict]:
    technical = role.family == "technical"
    points = {"LinkedIn": 2 + (2 if technical else 0), "Indeed": 3}
    reasons = {
        "LinkedIn": (
            "Reach professionals with a background in these technical skills."
            if technical else "Reach professionals interested in this type of role."
        ),
        "Indeed": (
            f"Reach a broad audience searching in {role.location}."
            if role.location else "Reach a broad audience actively searching for jobs."
        ),
    }
    if role.startup:
        points["Wellfound"] = 4 + (2 if technical else 0)
        reasons["Wellfound"] = (
            "Reach startup applicants with relevant technical experience."
            if technical else "Reach candidates interested in working at startups."
        )
    if role.work_mode == "remote":
        points["We Work Remotely"] = 5
        reasons["We Work Remotely"] = (
            f"Reach remote job seekers and specify the {role.location} location requirement."
            if role.location else "Reach candidates actively seeking remote work."
        )
    ranked = sorted(points, key=lambda name: (-points[name], name))[:3]
    return [{"name": name, "url": BOARDS[name], "reason": reasons[name]} for name in ranked]


def compose(role: ApprovedRole | dict) -> dict:
    """Create an editable, factual job post and report any missing information."""
    if isinstance(role, dict):
        role = ApprovedRole.model_validate(role)
    needed = ("company", "location", "work_mode", "employment_type", "apply", "responsibilities")
    missing = [field for field in needed if not getattr(role, field)]
    lines = [role.title]
    overview = [
        role.company,
        role.employment_type,
        role.location,
        role.work_mode.capitalize() if role.work_mode else None,
    ]
    if any(overview):
        lines.append(" · ".join(value for value in overview if value))
    lines.append("")
    if role.responsibilities:
        lines.append("What you will do")
        lines.extend(f"• {item}" for item in role.responsibilities)
        lines.append("")
    required = [item.label for item in role.criteria if item.priority == "required"]
    preferred = [item.label for item in role.criteria if item.priority == "preferred"]
    lines.append("What you will need")
    lines.extend(f"• {label}" for label in required)
    lines.append("")
    if preferred:
        lines.append("Useful additional experience")
        lines.extend(f"• {label}" for label in preferred)
        lines.append("")
    if role.compensation:
        lines.extend([f"Compensation: {role.compensation}", ""])
    if role.apply:
        lines.extend(["How to apply", role.apply])
    return {
        "text": "\n".join(lines).strip(),
        "ready": not missing,
        "missing": missing,
        "platforms": _recommendations(role),
    }
