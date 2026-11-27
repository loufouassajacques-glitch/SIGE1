import hashlib
import json
import os
import uuid
from datetime import datetime
from urllib.request import Request, urlopen
from flask import Flask, render_template, request, redirect, url_for, session, flash  # type: ignore[import]

from pymongo import MongoClient  

app = Flask(__name__)
#app.secret_key = "CLE_SECRET_SESSION_WEB_SIGE_STATS_2026_XYZ#!"

app.secret_key = os.environ.get("SECRET_KEY", "cle_secours_dev")
MONGO_URI = os.environ.get("MONGO_URI")
KOBO_TOKEN = os.environ.get("KOBO_TOKEN")
SECRET_SALT_ANTI_FRAUDE = os.environ.get("SECRET_SALT_ANTI_FRAUDE", "SIGE_CONGO_SECURE_TOKEN_2026_XYZ#!")





SECRET_SALT_ANTI_FRAUDE = "SIGE_CONGO_SECURE_TOKEN_2026_XYZ#!"

TRADUCTIONS = {
    "modules": {"statistiques": "Collecte Statistique Annuelle (DEP)"},
    "directions": {
        "dep_primaire": "DEP - Enseignement Général (Préscolaire/Primaire/Secondaire)",
        "dep_technique": "DEP - Enseignement Technique et Professionnel",
        "dep_superieur": "DEP - Enseignement Supérieur"
    },
    "validation": {
        "en_attente": "En attente de traitement",
        "valide": "Validé / Signé numériquement",
        "rejete": "Rejeté / Non conforme"
    }
}

#MONGO_URI = "mongodb+srv://loufouassajacques_db_user:066299253JL@cluster0.vcllst0.mongodb.net/?appName=Cluster0"
client = MongoClient(MONGO_URI)

# Séparation des bases de données MongoDB par sous-secteur DEP
DB_MAPPING = {
    "dep_primaire": client["sige_dep_general_db"],
    "dep_technique": client["sige_dep_technique_db"],
    "dep_superieur": client["sige_dep_superieur_db"]
}

# Configuration des Formulaires KoboToolbox avec les URLs API JSON officielles
#KOBO_TOKEN = "72e2251347b553e3d24e50f3ea9289c4be352d9c"
KOBO_CONFIG = {
    "dep_primaire": {
        "form_id": "aojGBEefrjxJhqRctPwm9L",
        "url": "https://kc.humanitarianresponse.info/api/v2/assets/aojGBEefrjxJhqRctPwm9L/data.json"
        #"url": "https://kobotoolbox.org"
    },
    "dep_technique": {
        "form_id": "aTech2345678901234567r",
        "url": "https://kobotoolbox.org"
    },
    "dep_superieur": {
        "form_id": "aSupE3456789012345678s",
        "url": "https://kobotoolbox.org"
    }
}

def generer_matricule_ecole(nom_ecole, code_departement="BZ"):
    nom_nettoye = "".join([c for c in nom_ecole.upper() if c.isalpha()])
    trigramme = nom_nettoye[:3] if len(nom_nettoye) >= 3 else "ECO"
    dept = str(code_departement).strip().upper()[:2] if code_departement else "BZ"
    suffixe_unique = str(uuid.uuid4().int)[:3]
    return f"{trigramme}{dept}26{suffixe_unique}"

def calculer_signature_statistique(doc):
    """Calcule l'empreinte de sécurité pour la DEP (Nettoyée de toute mention de facture)"""
    document_id = str(doc.get("_id", ""))
    module = "statistiques"
    statut = str(doc.get("validation_directeur", "en_attente"))
    infra = doc.get("statistiques_infra", {})
    eleves = str(infra.get("eleves_inscrits", 0))
    identite = str(doc.get("nom_ecole", ""))
    payload = f"{document_id}|{module}|{eleves}|{identite}|{statut}|{SECRET_SALT_ANTI_FRAUDE}"
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()

def recuperer_donnees_kobo(url, headers, timeout=15):
    requete = Request(url, headers=headers)
    with urlopen(requete, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = (request.form.get("password") or "").strip()
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        user = None
        user_dep = None
        for dep_key, db_instance in DB_MAPPING.items():
            found_user = db_instance["utilisateurs_dep"].find_one({"username": username})
            if found_user:
                user = found_user
                user_dep = dep_key
                break
                
        if user and (user.get("password") == password or user.get("password") == password_hash):
            session["user"] = username
            session["role"] = "dep"
            session["direction"] = user_dep
            return redirect(url_for("dashboard"))
        else:
            flash("Identifiant incorrect ou profil non assigné.", "danger")
    return render_template("login_statistiques.html")

@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))
        
    dep_actuelle = session["direction"]
    db_cible = DB_MAPPING[dep_actuelle]
    
    documents = list(db_cible["dep_statistiques"].find({"source": f"KoboToolbox_{dep_actuelle}"}))
    
    stats_par_dept = {}
    totaux_globaux = {"ecoles": 0, "eleves": 0, "salles": 0, "classes": 0, "enseignants": 0, "tables": 0}
    
    for doc in documents:
        dept = doc.get("departement", "BRAZZAVILLE").strip().upper()
        infra = doc.get("statistiques_infra", {})
        
        eleves = int(infra.get("eleves_inscrits", 0))
        salles = int(infra.get("nombre_salles", 0))
        classes = int(infra.get("nombre_classes", 0))
        enseignants = int(infra.get("nombre_enseignants", 0))
        tables = int(infra.get("nombre_tables_bancs", 0))
        
        if dept not in stats_par_dept:
            stats_par_dept[dept] = {"ecoles": 0, "eleves": 0, "salles": 0, "classes": 0, "enseignants": 0, "tables": 0}
            
        stats_par_dept[dept]["ecoles"] += 1
        stats_par_dept[dept]["eleves"] += eleves
        stats_par_dept[dept]["salles"] += salles
        stats_par_dept[dept]["classes"] += classes
        stats_par_dept[dept]["enseignants"] += enseignants
        stats_par_dept[dept]["tables"] += tables
        
        totaux_globaux["ecoles"] += 1
        totaux_globaux["eleves"] += eleves
        totaux_globaux["salles"] += salles
        totaux_globaux["classes"] += classes
        totaux_globaux["enseignants"] += enseignants
        totaux_globaux["tables"] += tables
        
        doc["mod_label"] = TRADUCTIONS["modules"].get("statistiques")
        doc["val_label"] = TRADUCTIONS["validation"].get(doc.get("validation_directeur"), doc.get("validation_directeur"))
        nom_ecole = doc.get("nom_ecole") or "Établissement Inconnu"
        matricule = doc.get("matricule_ecole") or "NON_IMMATRICULE"
        doc["affichage_nom"] = f"[{matricule}] {nom_ecole}"
        
        if doc.get("signature_securite") == calculer_signature_statistique(doc):
            doc["status_anti_fraude"] = "✅ Authentique"
        else:
            doc["status_anti_fraude"] = "❌ FALSIFIÉ !"
            
    dir_label = TRADUCTIONS["directions"].get(dep_actuelle, "DEP")
    
    return render_template(
        "dashboard_statistiques.html", 
        docs=documents, 
        dir_label=dir_label, 
        traductions=TRADUCTIONS,
        totaux=totaux_globaux,
        stats_departements=json.dumps(stats_par_dept)
    )

@app.route("/synchroniser")
def synchroniser():
    if "user" not in session:
        return redirect(url_for("login"))
        
    dep_actuelle = session["direction"]
    db_cible = DB_MAPPING[dep_actuelle]
    config_kobo = KOBO_CONFIG[dep_actuelle]
    dir_label = TRADUCTIONS["directions"].get(dep_actuelle, "DEP")
    
    headers = {"Authorization": f"Token {KOBO_TOKEN}"}
    try:
        donnees = recuperer_donnees_kobo(config_kobo["url"], headers)
        enregistrements = donnees.get("results", [])
        
        insertions = 0
        for item in enregistrements:
            kobo_id = item.get("_id")
            if not db_cible["dep_statistiques"].find_one({"kobo_id": kobo_id}):
                
                code_dept = item.get("departement", "BZ")
                nom_ecole = item.get("nom_ecole", "École Inconnue")
                code_national = generer_matricule_ecole(nom_ecole, code_dept)
                
                # Reconstitution propre et sécurisée de la structure d'infrastructure collectée
                nouvelles_stats = {
                    "kobo_id": kobo_id,
                    "matricule_ecole": code_national,
                    "departement": str(code_dept).strip().upper(),
                    "source": f"KoboToolbox_{dep_actuelle}",
                    "module_principal": "statistiques",
                    "nom_ecole": nom_ecole,
                    "statistiques_infra": {
                        "eleves_inscrits": int(item.get("eleves_inscrits", 0)),
                        "nombre_salles": int(item.get("nombre_salles", 0)),
                        "nombre_classes": int(item.get("nombre_classes", 0)),
                        "nombre_enseignants": int(item.get("nombre_enseignants", 0)),
                        "nombre_tables_bancs": int(item.get("nombre_tables_bancs", 0))
                    },
                    "validation_directeur": "en_attente",
                    "date_saisie": item.get("_submission_time", datetime.now().isoformat())
                }
                nouvelles_stats["signature_securite"] = calculer_signature_statistique(nouvelles_stats)
                db_cible["dep_statistiques"].insert_one(nouvelles_stats)
                insertions += 1
                
        flash(f"Synchronisation {dir_label} réussie ! {insertions} formulaires intégrés.", "success")
    except Exception as e:
        flash(f"Erreur d'accès à KoboToolbox pour la section {dep_actuelle} : {str(e)}", "danger")
        
    return redirect(url_for("dashboard"))

if __name__ == "__main__":
    app.run(port=5000, debug=True)