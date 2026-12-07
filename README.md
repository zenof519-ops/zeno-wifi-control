# Zeno WiFi Control

Tableau de bord web indépendant pour préparer la gestion des accès au MiFi Celtis LTE.

## État actuel

- Le tableau de bord web gère les codes localement dans le navigateur.
- La passerelle bridge/bridge.py est une première intégration **en lecture seule** avec le MiFi.
- La passerelle écoute uniquement sur 127.0.0.1:8765 (le PC local).
- Les identifiants du routeur sont saisis dans l'interface et conservés uniquement en mémoire par le processus Python. Ils disparaissent à l'arrêt ou à la déconnexion.
- Aucune commande de blocage, de déblocage, de filtrage MAC ou de modification du routeur n'est exposée.
- Le portail captif, l'authentification des codes, leur association réelle à une adresse MAC et l'expiration automatique ne sont pas encore opérationnels.

## Lancer la passerelle sur Windows 11

1. Le PC doit être connecté au Wi-Fi **Zeno** du MiFi Celtis.
2. Installer Python 3.10 ou plus récent si nécessaire.
3. Télécharger le dépôt GitHub sur le PC, puis ouvrir le dossier bridge.
4. Double-cliquer sur LANCER.bat (ou lancer py -3 bridge.py dans un terminal).
5. Garder la fenêtre ouverte pendant l'utilisation.
6. Sur ce même PC, ouvrir le tableau de bord : https://zenof519-ops.github.io/zeno-wifi-control/.

La passerelle est locale au PC. Ouvrir le site depuis un téléphone ne permet pas, à lui seul, d'utiliser le service qui tourne sur le PC.

## Sécurité

- Le serveur est lié à 127.0.0.1, pas à toutes les interfaces réseau.
- Les identifiants ne sont ni écrits dans un fichier, ni enregistrés dans localStorage, ni affichés dans les journaux.
- Le service utilise HTTP Digest pour interroger le routeur.
- Arrêter la fenêtre du terminal ou utiliser le bouton de déconnexion pour effacer les identifiants de la mémoire.
- Ne jamais partager de capture contenant le mot de passe, les cookies ou les en-têtes d'authentification.

## API locale

- GET /api/health : état du service.
- POST /api/connect : vérifie les identifiants et lit les listes d'appareils.
- GET /api/devices : relit les appareils.
- POST /api/logout : efface les identifiants en mémoire.

La réponse attendue du firmware contient client_list et/ou known_devices_list. Si le format du firmware diffère, l'adaptateur devra être ajusté après observation de la réponse réelle.

## Prochaine validation

Tester la passerelle sur le PC connecté au MiFi et vérifier que les vrais clients apparaissent. Les commandes Bloquer/Activer ne seront ajoutées qu'après validation distincte et protection explicite de l'appareil administrateur.
