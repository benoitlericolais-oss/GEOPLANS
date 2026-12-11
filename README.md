# GEO-PLANS 5 — version 5.0.0.dev1 (étapes 1 et 2)

Contenu : projet (création, ouverture, enregistrement), import de PDF, images, DXF/DWG, dossiers et ZIP
(copie des sources en lecture seule + empreinte SHA-256), proposition automatique de l'exploitant, du réseau
et du type de page, fiche de classement (exploitant, réseau, classe A/B/C, statut, date, échelle),
liste des réponses manquantes, visionneuse de page, carte Plan IGN / orthophoto avec recherche d'adresse et
coordonnées Lambert 93 (ou CC42 à CC50) sous la souris. Le calage arrive à l'étape 3.

## Obtenir l'exe Windows
Double-cliquer sur `fabriquer_exe.bat` (Python 3.12 ou 3.13 doit être installé, case « Add to PATH »).
Résultat : `dist\GEO-PLANS5.exe`. Le script lance d'abord les tests.

## Lancer sans exe
    py -m venv .venv && .venv\Scripts\activate && pip install -e .[dev]
    python -m geoplans5

Journal : %LOCALAPPDATA%\GEO-PLANS\logs\geoplans5.log
