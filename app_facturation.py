import hashlib
import json
import os
import io
from datetime import datetime
from urllib.request import Request, urlopen
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file  # pyright: ignore[reportMissingImports]  # Installez Flask dans l'interpréteur actif : pip install flask

# Si vous voyez une erreur "Import 'flask' could not be resolved", installez Flask avec :
#    pip install flask
from pymongo import MongoClient
from reportlab.lib import colors

app = Flask(__name__)
app.secret_key = "CLE_SECRET_SESSION_WEB_SIGE_FACTURE_2026_XYZ#!"

SECRET_SALT_ANTI_FRAUDE = "SIGE_CONGO_SECURE_TOKEN_2026_XYZ#!"

TRADUCTIONS = {
    "modules": {"facturation": "Émission de Facture & Transfert"},
    "directions": {
        "dacep": "DACEP (Agrément & Transfert Écoles Privées)",
        "dedpsa": "DEDPSA (Diplômes Élémentaires)",
        "dec": "DEC (Examens & Concours Secondaires)",
        "rectorat": "Rectorat (Enseignement Supérieur)",
        "dos": "DOS (Transfert Privé vers Public)"
    },
    "actes": {
        "agrement": "Demande d'Agrément d'école privée",
        "transfert_ecole": "Transfert de site d'école privée",
        "cepe": "CEPE", "autre_del": "Autre diplôme Épsea", "bepc": "BEPC", "bac": "BACCALAUREAT"
    },
    "departements": {
        "11": "Bouenza", "12": "Brazzaville", "13": "Cuvette", "14": "Cuvette-Ouest",
        "15": "Kouilou", "16": "Lékoumou", "17": "Likouala", "18": "Niari",
        "19": "Plateaux", "20": "Pool", "21": "Sangha", "22": "Pointe-Noire"
    },
    "validation": {
        "en_attente": "En attente de traitement",
        "valide": "Validé / Signé numériquement",
        "rejete": "Rejeté / Non conforme"
    }
}

MONGO_URI = "mongodb+srv://loufouassajacques_db_user:066299253JL@cluster0.vcllst0.mongodb.net/?appName=Cluster0"
client = MongoClient(MONGO_URI)
db = client["mppssa_facturation_db"]

factures_col = db["factures"]
users_col = db["utilisateurs_facturation"]

#KOBO_TOKEN = "31774944c1635aee92fede144cb43661ba8ed3cc"
#FORM_ID_FACTURES = "aymforTxPMRytyBiWDLPnL"
#KOBO_URL_FACTURES = f"https://kobotoolbox.org{FORM_ID_FACTURES}/data.json"

KOBO_TOKEN = "72e2251347b553e3d24e50f3ea9289c4be352d9c"  # À remplacer par votre clé API Kobo
FORM_ID = "anSExhktvudb76ZbF7wkPP"            # Identifiant de votre XLSForm
KOBO_URL = f"https://kc.humanitarianresponse.info/api/v2/assets/{FORM_ID}/data.json"


def calculer_signature_facture(doc):
    # CORRECTION : Utiliser le kobo_id qui est déjà présent au moment de l'insertion
    facture_id = str(doc.get("kobo_id", ""))
    module = "facturation"
    statut = str(doc.get("validation_directeur", "en_attente"))
    montant = str(doc.get("montant_facture", 0.0))
    identite = str(doc.get("beneficiaire_nom", ""))
    payload = f"{facture_id}|{module}|{montant}|{identite}|{statut}|{SECRET_SALT_ANTI_FRAUDE}"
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
        user = users_col.find_one({"username": username})
        
        if user and (user.get("password") == password or user.get("password") == password_hash):
            session["user"] = username
            session["role"] = user.get("role", "directeur")
            session["direction"] = user.get("direction", "dacep")
            return redirect(url_for("dashboard"))
        else:
            flash("Identifiant ou mot de passe incorrect.", "danger")
    return render_template("login_facturation.html")

@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))
        
    requete_filtre = {"source": "KoboToolbox_Factures", "direction_emet": session["direction"]}
    documents = list(factures_col.find(requete_filtre))
    
    for doc in documents:
        doc["mod_label"] = TRADUCTIONS["modules"].get("facturation")
        doc["val_label"] = TRADUCTIONS["validation"].get(doc.get("validation_directeur"), doc.get("validation_directeur"))
        doc["affichage_nom"] = doc.get("beneficiaire_nom") or "Inconnu"
        
        if doc.get("signature_securite") == calculer_signature_facture(doc):
            doc["status_anti_fraude"] = "✅ Authentique"
        else:
            doc["status_anti_fraude"] = "❌ FALSIFIÉ !"
            
    dir_label = TRADUCTIONS["directions"].get(session["direction"], session["direction"].upper())
    return render_template("dashboard_facturation.html", docs=documents, dir_label=dir_label, traductions=TRADUCTIONS)


@app.route("/synchroniser")
def synchroniser():
    if "user" not in session:
        return redirect(url_for("login"))
        
    headers = {"Authorization": f"Token {KOBO_TOKEN}"}
    try:
        donnees = recuperer_donnees_kobo(KOBO_URL, headers)
        enregistrements = donnees.get("results", [])
        
        insertions = 0
        # CORRECTION FLASH : On nettoie d'abord les anciennes fausses signatures d'essai en base
        # factures_col.delete_many({"signature_securite": {"$exists": True}}) # Optionnel: Décommenter si nécessaire
        
        for item in enregistrements:
            kobo_id = item.get("_id")
            if not factures_col.find_one({"kobo_id": kobo_id}):
                nouvel_acte = {
                    "kobo_id": kobo_id,
                    "source": "KoboToolbox_Factures",
                    "module_principal": "facturation",
                    "direction_emet": item.get("direction_emet", session["direction"]),
                    "type_acte": item.get("type_acte"),
                    "beneficiaire_nom": item.get("beneficiaire_nom", "Inconnu"),
                    "montant_facture": float(item.get("montant_facture", 0.0)),
                    "validation_directeur": "en_attente",
                    "date_saisie": item.get("_submission_time", datetime.now().isoformat())
                }
                # La signature sera maintenant stable car kobo_id est rempli !
                nouvel_acte["signature_securite"] = calculer_signature_facture(nouvel_acte)
                factures_col.insert_one(nouvel_acte)
                insertions += 1
                
        flash(f"Synchronisation réussie ! {insertions} nouvelles factures ajoutées.", "success")
    except Exception as e:
        flash(f"Erreur lors de la synchronisation : {str(e)}", "danger")
        
    return redirect(url_for("dashboard"))

if __name__ == "__main__":
    app.run(port=5001, debug=True)