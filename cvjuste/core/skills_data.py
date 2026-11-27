"""Dictionnaire de compétences avec synonymes FR/EN.

Clé = libellé affiché ; valeur = variantes reconnues (comparées sans accents, en minuscules).
Tu peux compléter ce fichier avec ton propre métier : l'analyse l'utilisera aussitôt.
"""

SKILLS: dict[str, list[str]] = {
    # Langages et outils techniques
    "Python": ["python"],
    "Java": ["java"],
    "JavaScript": ["javascript", "js", "ecmascript"],
    "TypeScript": ["typescript", "ts"],
    "C#": ["c#", "csharp", ".net", "dotnet"],
    "C++": ["c++", "cpp"],
    "PHP": ["php"],
    "Go": ["golang"],
    "Rust": ["rust"],
    "Kotlin": ["kotlin"],
    "Swift": ["swift"],
    "SQL": ["sql", "postgresql", "postgres", "mysql", "sql server", "oracle sql", "t-sql", "pl/sql"],
    "NoSQL": ["nosql", "mongodb", "cassandra", "dynamodb", "redis"],
    "React": ["react", "react.js", "reactjs"],
    "Angular": ["angular"],
    "Vue.js": ["vue", "vue.js", "vuejs"],
    "Node.js": ["node", "node.js", "nodejs"],
    "Django": ["django"],
    "Flask": ["flask"],
    "FastAPI": ["fastapi"],
    "Spring": ["spring", "spring boot"],
    "Laravel": ["laravel"],
    "HTML/CSS": ["html", "css", "html5", "css3"],
    "API REST": ["api rest", "rest api", "restful", "api"],
    "GraphQL": ["graphql"],
    "Git": ["git", "github", "gitlab", "bitbucket"],
    "Docker": ["docker", "conteneurisation", "containerization"],
    "Kubernetes": ["kubernetes", "k8s"],
    "CI/CD": ["ci/cd", "integration continue", "continuous integration", "jenkins", "github actions", "gitlab ci"],
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure"],
    "GCP": ["gcp", "google cloud"],
    "Linux": ["linux", "unix", "bash"],
    "Terraform": ["terraform", "infrastructure as code", "iac"],
    "Tests automatisés": ["tests unitaires", "unit testing", "unit tests", "tdd", "pytest", "jest", "tests automatises", "automated testing"],
    "Cybersécurité": ["cybersecurite", "cybersecurity", "securite informatique", "information security", "iso 27001", "pentest"],
    "Réseaux": ["reseaux", "networking", "tcp/ip", "cisco"],
    # Data / IA
    "Analyse de données": ["analyse de donnees", "data analysis", "analyse des donnees", "data analytics"],
    "Machine learning": ["machine learning", "apprentissage automatique", "ml", "scikit-learn", "sklearn"],
    "Deep learning": ["deep learning", "tensorflow", "pytorch", "keras"],
    "IA générative": ["ia generative", "generative ai", "llm", "genai"],
    "Pandas": ["pandas", "numpy"],
    "Power BI": ["power bi", "powerbi"],
    "Tableau": ["tableau software", "tableau"],
    "Excel": ["excel", "tableaux croises dynamiques", "pivot tables", "vba"],
    "Statistiques": ["statistiques", "statistics", "econometrie", "econometrics"],
    "ETL": ["etl", "elt", "data pipeline", "pipelines de donnees", "airflow", "dbt"],
    "A/B testing": ["a/b testing", "ab testing", "a/b test", "a/b tests", "tests a/b", "test a/b"],
    "Big Data": ["big data", "spark", "hadoop", "databricks", "snowflake"],
    # Produit / projet
    "Gestion de projet": ["gestion de projet", "project management", "chef de projet", "pilotage de projet", "conduite de projet"],
    "Agile / Scrum": ["agile", "scrum", "kanban", "safe", "sprint"],
    "Jira": ["jira", "confluence"],
    "Product management": ["product management", "product owner", "product manager", "gestion de produit", "roadmap"],
    "UX/UI": ["ux", "ui", "ux/ui", "figma", "design d'interface", "user experience", "experience utilisateur"],
    "Gestion des parties prenantes": ["parties prenantes", "stakeholder management", "stakeholders"],
    "Budget": ["budget", "budgetaire", "budgeting", "p&l"],
    # Business / finance
    "Comptabilité": ["comptabilite", "accounting", "comptable", "bilan", "ifrs", "ohada", "syscohada"],
    "Contrôle de gestion": ["controle de gestion", "management control", "financial control", "reporting financier", "financial reporting"],
    "Audit": ["audit", "auditing", "controle interne", "internal control"],
    "Fiscalité": ["fiscalite", "tax", "taxation", "tva", "vat"],
    "Trésorerie": ["tresorerie", "treasury", "cash management"],
    "SAP": ["sap"],
    "ERP": ["erp", "odoo", "sage"],
    "Analyse financière": ["analyse financiere", "financial analysis", "modelisation financiere", "financial modeling"],
    # Marketing / vente
    "Marketing digital": ["marketing digital", "digital marketing", "webmarketing", "marketing numerique"],
    "SEO": ["seo", "referencement naturel"],
    "SEA": ["sea", "google ads", "adwords", "referencement payant"],
    "Réseaux sociaux": ["reseaux sociaux", "social media", "community management", "community manager"],
    "CRM": ["crm", "salesforce", "hubspot"],
    "Prospection": ["prospection", "prospecting", "lead generation", "generation de leads", "business development", "developpement commercial"],
    "Négociation": ["negociation", "negotiation"],
    "Relation client": ["relation client", "customer service", "service client", "customer success", "satisfaction client"],
    "Content marketing": ["content marketing", "redaction web", "copywriting", "strategie de contenu", "content strategy"],
    "Google Analytics": ["google analytics", "ga4"],
    # RH / juridique / logistique
    "Recrutement": ["recrutement", "recruitment", "talent acquisition", "sourcing"],
    "Paie": ["paie", "payroll"],
    "Droit du travail": ["droit du travail", "employment law", "labor law"],
    "Droit des affaires": ["droit des affaires", "business law", "corporate law", "droit des societes"],
    "Supply chain": ["supply chain", "chaine logistique", "logistique", "logistics", "approvisionnement", "procurement", "achats"],
    "Gestion des stocks": ["gestion des stocks", "inventory management", "stock management"],
    "Qualité": ["qualite", "quality assurance", "iso 9001", "lean", "six sigma", "amelioration continue", "continuous improvement"],
    "HSE": ["hse", "qhse", "sante securite", "health and safety"],
    # Compétences transversales (poids plus faible dans le score)
    "Communication": ["communication", "communiquer"],
    "Travail en équipe": ["travail en equipe", "teamwork", "collaboration", "collaborer"],
    "Leadership": ["leadership", "management d'equipe", "team management", "encadrement", "manager une equipe", "people management"],
    "Résolution de problèmes": ["resolution de problemes", "problem solving", "problem-solving"],
    "Organisation": ["organisation", "organisation du travail", "time management", "gestion du temps", "organized"],
    "Anglais": ["anglais", "english", "bilingue", "bilingual", "toeic", "ielts", "toefl"],
    "Français": ["francais", "french"],
    "Pack Office": ["pack office", "microsoft office", "ms office", "word", "powerpoint", "outlook"],
}

# Compétences transversales : comptent moins, parce que tous les CV les revendiquent.
SOFT = {"Communication", "Travail en équipe", "Leadership", "Résolution de problèmes", "Organisation"}

# Variantes ambiguës (mots courants par ailleurs) : reconnues seulement si elles
# commencent par une majuscule dans le texte d'origine (« Tableau », « Word », « ML »…).
AMBIGUOUS = {"ts", "ml", "ui", "ux", "sea", "go", "tableau", "word", "rust", "swift", "sap", "api", "safe", "spark", "sage"}
