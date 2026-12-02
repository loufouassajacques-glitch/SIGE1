import hashlib
from pymongo import MongoClient

# CONFIGURATION DE LA CONNEXION MONGODB ATLAS
MONGO_URI = "mongodb+srv://loufouassajacques_db_user:066299253JL@cluster0.vcllst0.mongodb.net/?appName=Cluster0"
client = MongoClient(MONGO_URI)

def generer_hash(mot_de_passe):
    return hashlib.sha256(mot_de_passe.encode()).hexdigest()

def initialiser_statistiques():
    print("--- Initialisation des bases Statistiques (3 DEP) ---")
    
    comptes_dep = {
        "dep_primaire": {
            "db_name": "sige_dep_general_db",
            "user": {
                "username": "dep_general",
                "password": generer_hash("General2026!"),
                "role": "dep",
                "direction": "dep_primaire"  # Ajout de sécurité pour confirmer la direction
            }
        },
        "dep_technique": {
            "db_name": "sige_dep_technique_db",
            "user": {
                "username": "dep_technique",
                "password": generer_hash("Technique2026!"),
                "role": "dep",
                "direction": "dep_technique"  # Ajout de sécurité pour confirmer la direction
            }
        },
        "dep_superieur": {
            "db_name": "sige_dep_superieur_db",
            "user": {
                "username": "dep_superieur",
                "password": generer_hash("Superieur2026!"),
                "role": "dep",
                "direction": "dep_superieur"  # Ajout de sécurité pour confirmer la direction
            }
        }
    }
    
    for dep_key, config in comptes_dep.items():
        db_instance = client[config["db_name"]]
        users_col = db_instance["utilisateurs_dep"]
        
        # Nettoyage de la collection spécifique pour éviter les doublons
        users_col.delete_many({})
        
        # Insertion du compte DEP sécurisé
        users_col.insert_one(config["user"])
        print(f"✅ Compte '{config['user']['username']}' initialisé dans la base '{config['db_name']}'.")

if __name__ == "__main__":
    try:
        initialiser_statistiques()
        print("\n🚀 Tous les comptes administratifs DEP du SIGE Congo ont été réinitialisés avec succès !")
    except Exception as e:
        print(f"❌ Erreur lors de la configuration de la base MongoDB : {str(e)}")