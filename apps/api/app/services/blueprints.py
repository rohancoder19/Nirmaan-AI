"""Reusable mini-project architectural blueprints (starting specs only — always customized by AI)."""

from typing import Any, Optional

BLUEPRINTS: dict[str, dict[str, Any]] = {
    "student_management": {
        "keywords": ["student management", "student portal", "student record", "student database", "student crud"],
        "title": "Student Management System",
        "recommended_stack": "react-vite-express-mongodb",
        "core_features": [
            "Responsive dashboard with total students, departments, GPA/status KPIs",
            "Student registration form with client & server validation",
            "Student listing table with search, department/status filtering, and sorting",
            "Edit & delete student operations with confirmation",
            "Persistent CRUD database storage with seed data",
            "Loading states, error banners, and success toast notifications",
        ],
        "api_contracts": [
            {"method": "GET", "path": "/api/health", "purpose": "Backend & DB health status"},
            {"method": "GET", "path": "/api/students", "purpose": "List students with optional ?search=&department=&status="},
            {"method": "GET", "path": "/api/students/:id", "purpose": "Get single student by ID"},
            {"method": "POST", "path": "/api/students", "purpose": "Create student with validation"},
            {"method": "PUT", "path": "/api/students/:id", "purpose": "Update student by ID"},
            {"method": "DELETE", "path": "/api/students/:id", "purpose": "Delete student by ID"},
            {"method": "GET", "path": "/api/stats", "purpose": "Dashboard summary metrics"},
        ],
        "db_entities": ["Student(studentId, fullName, email, department, year, gpa, phone, status, createdAt)"],
    },
    "library_management": {
        "keywords": ["library management", "book issue", "library system", "books catalog"],
        "title": "Library Management System",
        "recommended_stack": "react-vite-express-mongodb",
        "core_features": ["Book catalog CRUD", "Member management", "Issue/return tracking", "Search & availability filter", "Due date status"],
        "api_contracts": [
            {"method": "GET", "path": "/api/health", "purpose": "Health"},
            {"method": "GET", "path": "/api/books", "purpose": "List/search books"},
            {"method": "POST", "path": "/api/books", "purpose": "Add book"},
            {"method": "PUT", "path": "/api/books/:id", "purpose": "Update/borrow/return book"},
            {"method": "DELETE", "path": "/api/books/:id", "purpose": "Delete book"},
        ],
        "db_entities": ["Book(isbn, title, author, category, copiesAvailable, totalCopies)", "Loan(bookId, memberName, issuedAt, dueDate, returnedAt)"],
    },
    "hospital_management": {
        "keywords": ["hospital management", "clinic management", "patient management", "doctor appointment"],
        "title": "Hospital Management System",
        "recommended_stack": "react-vite-express-mongodb",
        "core_features": ["Patient records CRUD", "Doctor directory", "Appointment scheduling", "Status tracking & search"],
        "api_contracts": [
            {"method": "GET", "path": "/api/health", "purpose": "Health"},
            {"method": "GET", "path": "/api/patients", "purpose": "List patients"},
            {"method": "POST", "path": "/api/patients", "purpose": "Register patient"},
            {"method": "GET", "path": "/api/appointments", "purpose": "List appointments"},
            {"method": "POST", "path": "/api/appointments", "purpose": "Book appointment"},
        ],
        "db_entities": ["Patient", "Doctor", "Appointment"],
    },
    "quiz_app": {
        "keywords": ["quiz app", "online quiz", "trivia", "mcq"],
        "title": "Online Quiz Application",
        "recommended_stack": "react-vite",
        "core_features": ["Category selection", "Timed MCQ questions", "Instant answer feedback", "Score summary & review", "High-score persistence"],
        "api_contracts": [],
        "db_entities": ["QuizScore(category, score, total, completedAt)"],
    },
    "todo_app": {
        "keywords": ["todo", "to-do", "task list", "task manager", "kanban", "pomodoro"],
        "title": "To-Do / Task Manager",
        "recommended_stack": "html-tailwind-js",
        "core_features": ["Add/edit/delete tasks", "Complete toggle", "Priority & filter tabs", "Search", "Persistence"],
        "api_contracts": [],
        "db_entities": ["Task(id, title, priority, status, dueDate)"],
    },
    "expense_tracker": {
        "keywords": ["expense tracker", "budget tracker", "finance tracker", "income expense"],
        "title": "Expense Tracker",
        "recommended_stack": "react-vite",
        "core_features": ["Income & expense CRUD", "Category breakdown", "Summary balance KPIs", "Monthly filter", "CSV export / persistence"],
        "api_contracts": [],
        "db_entities": ["Transaction(id, title, amount, type, category, date)"],
    },
    "weather_app": {
        "keywords": ["weather app", "weather dashboard", "forecast app"],
        "title": "Weather Application",
        "recommended_stack": "html-tailwind-js",
        "core_features": ["City search", "Current conditions card", "5-day forecast", "Unit toggle (°C/°F)", "Saved favorite cities", "Open-Meteo live free API (no key needed)"],
        "api_contracts": [],
        "db_entities": ["SavedCity"],
    },
    "ecommerce": {
        "keywords": ["e-commerce", "ecommerce", "online store", "shopping cart", "shop"],
        "title": "E-Commerce Website",
        "recommended_stack": "react-vite",
        "core_features": ["Product catalog & categories", "Search & price filters", "Product detail modal/page", "Persistent shopping cart", "Checkout form & confirmation"],
        "api_contracts": [],
        "db_entities": ["Product", "CartItem", "Order"],
    },
    "portfolio": {
        "keywords": ["portfolio", "personal website", "resume website"],
        "title": "Portfolio Website",
        "recommended_stack": "html-tailwind-js",
        "core_features": ["Responsive navbar", "Hero section", "Skills grid", "Filterable projects", "Dark/light toggle", "Validated contact form"],
        "api_contracts": [],
        "db_entities": [],
    },
    "blog": {
        "keywords": ["blog app", "blog platform", "cms", "article platform"],
        "title": "Blog Application",
        "recommended_stack": "react-vite-express-mongodb",
        "core_features": ["Post listing & reading view", "Create/edit/delete posts", "Tags & search", "Draft/published status"],
        "api_contracts": [
            {"method": "GET", "path": "/api/posts", "purpose": "List posts"},
            {"method": "POST", "path": "/api/posts", "purpose": "Create post"},
            {"method": "PUT", "path": "/api/posts/:id", "purpose": "Update post"},
            {"method": "DELETE", "path": "/api/posts/:id", "purpose": "Delete post"},
        ],
        "db_entities": ["Post(title, slug, content, author, tags, published, createdAt)"],
    },
    "chat_app": {
        "keywords": ["chat app", "messaging app", "realtime chat"],
        "title": "Chat Application",
        "recommended_stack": "react-vite-express-mongodb",
        "core_features": ["Channels/rooms", "Real-time message send/receive", "Message history persistence", "Typing/status indicator"],
        "api_contracts": [{"method": "GET", "path": "/api/messages", "purpose": "Fetch room messages"}, {"method": "POST", "path": "/api/messages", "purpose": "Send message"}],
        "db_entities": ["Message(room, sender, content, timestamp)"],
    },
    "attendance": {
        "keywords": ["attendance management", "attendance tracker", "attendance system"],
        "title": "Attendance Management System",
        "recommended_stack": "react-vite-express-mongodb",
        "core_features": ["Daily mark present/absent/late", "Attendance percentage report", "Date & class filtering", "CSV export"],
        "api_contracts": [{"method": "GET", "path": "/api/attendance", "purpose": "Query attendance"}, {"method": "POST", "path": "/api/attendance", "purpose": "Mark attendance"}],
        "db_entities": ["Student", "AttendanceRecord(studentId, date, status)"],
    },
    "notes_app": {
        "keywords": ["notes app", "note taking", "markdown notes"],
        "title": "Notes Application",
        "recommended_stack": "html-tailwind-js",
        "core_features": ["Create/edit/delete notes", "Color/tag categories", "Pin & search notes", "Markdown preview", "Persistence"],
        "api_contracts": [],
        "db_entities": ["Note(id, title, body, tags, pinned, updatedAt)"],
    },
    "employee_management": {
        "keywords": ["employee management", "hr system", "staff directory", "payroll"],
        "title": "Employee Management System",
        "recommended_stack": "react-vite-express-mongodb",
        "core_features": ["Employee directory CRUD", "Department & role filtering", "Salary/status tracking", "Dashboard KPIs", "Form validation"],
        "api_contracts": [
            {"method": "GET", "path": "/api/employees", "purpose": "List/search employees"},
            {"method": "POST", "path": "/api/employees", "purpose": "Create employee"},
            {"method": "PUT", "path": "/api/employees/:id", "purpose": "Update employee"},
            {"method": "DELETE", "path": "/api/employees/:id", "purpose": "Delete employee"},
        ],
        "db_entities": ["Employee(employeeId, name, email, department, role, salary, status)"],
    },
}


def match_blueprint(prompt: str) -> Optional[dict[str, Any]]:
    lower = prompt.lower()
    for bp_id, bp in BLUEPRINTS.items():
        if any(kw in lower for kw in bp["keywords"]):
            return {"id": bp_id, **bp}
    return None


def list_blueprints() -> list[dict[str, Any]]:
    return [{"id": k, "title": v["title"], "recommended_stack": v["recommended_stack"], "core_features": v["core_features"]} for k, v in BLUEPRINTS.items()]
