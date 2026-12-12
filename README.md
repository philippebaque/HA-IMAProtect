# IMA Protect pour Home Assistant

Intégration personnalisée (**Custom Component**) pour **Home Assistant** permettant de consulter l’état et de piloter votre alarme **IMA Protect** depuis votre tableau de bord et vos automatisations.

---

## Fonctionnalités

- **Entité `alarm_control_panel`** compatible avec la carte Panneau d’alarme de Home Assistant :
  - **Désarmé** (`disarmed`) ↔ `off`
  - **Armé (Domicile / Partiel)** (`armed_home`) ↔ `partial`
  - **Armé (Absent / Total)** (`armed_away`) ↔ `on`
- **Configuration 100 % via l’interface graphique** (`ConfigFlow` + `OptionsFlow`).
- **Persistance automatique des cookies** rafraîchis par le serveur (`Set-Cookie`) dans la configuration Home Assistant.
- **Notification de reconnexion (`reauth`)** dans Home Assistant si la session vient à expirer.

---

## Pourquoi une connexion par cookie ?

Le portail client IMA Protect (`https://www.imaprotect.com/fr/client/login`) protège l’authentification par **Google reCAPTCHA invisible** et par un pare-feu applicatif (F5 BIG-IP).

Plutôt que d’automatiser ou de contourner ces protections, cette intégration réutilise légitimement votre session ouverte dans votre navigateur :
- Lecture d’état : `GET /fr/client/management/status`
- Pilotage : extraction du jeton CSRF `<alarm-status token="...">` sur `/fr/client/management` puis `POST /fr/client/management/status`

---

## Installation sur Home Assistant

### Méthode 1 : Via le Marketplace intégré (Home Assistant 2026.11+, recommandée)

Depuis Home Assistant **2026.11**, HACS est intégré nativement dans Home Assistant sous le nom **Marketplace** *(un compte GitHub connecté dans Home Assistant est requis pour les dépôts personnalisés)* :

1. Dans Home Assistant, ouvrez **Paramètres → Marketplace**.
2. Si ce n’est pas déjà fait, connectez votre compte GitHub lorsque Home Assistant vous y invite (nécessaire uniquement pour les dépôts personnalisés).
3. Cliquez sur le menu **⋮** (en haut à droite) → **Dépôts personnalisés** (*Custom repositories*).
4. Renseignez :
   - **Dépôt** : `https://github.com/philippebaque/HA-IMAProtect`
   - **Catégorie** : `Integration`
5. Ajoutez le dépôt, recherchez **IMA Protect** et installez-le.

### Méthode 2 : Via HACS (versions de Home Assistant < 2026.11)

1. Ouvrez **HACS → Intégrations → ⋮ → Dépôts personnalisés**.
2. Ajoutez `https://github.com/philippebaque/HA-IMAProtect` avec la catégorie **Integration**.
3. Téléchargez **IMA Protect**, puis **redémarrez Home Assistant**.

### Méthode 3 : Installation manuelle (sans Marketplace ni HACS)

1. Téléchargez ce dépôt (ou cliquez sur **Code → Download ZIP** sur GitHub).
2. Copiez le dossier `custom_components/imaprotect` dans le répertoire `config/custom_components/` de votre instance Home Assistant (via Samba, SSH, File Editor ou Studio Code Server) :
   ```text
   config/
   └── custom_components/
       └── imaprotect/
           ├── __init__.py
           ├── alarm_control_panel.py
           ├── api.py
           ├── config_flow.py
           ├── const.py
           ├── coordinator.py
           ├── manifest.json
           ├── strings.json
           └── translations/
               ├── en.json
               └── fr.json
   ```
3. **Redémarrez Home Assistant**.

---

## Configuration

### Étape 1 : Récupérer votre en-tête `Cookie` depuis le navigateur

> **Note :** Les cookies de session (`imainternational`) et de sécurité (`TS01...`) sont marqués `HttpOnly`. La méthode la plus fiable consiste à copier la ligne `cookie:` depuis l’onglet **Réseau**.

1. Connectez-vous sur `https://www.imaprotect.com/fr/client/login` (cochez **Se souvenir de moi**).
2. Rendez-vous sur `https://www.imaprotect.com/fr/client/management`.
3. Ouvrez les **Outils de développement** (`Cmd + Option + I` sur macOS, `F12` sur Windows/Linux) → onglet **Réseau (Network)**.
4. Activez le filtre **Fetch/XHR** et tapez `status` *(rechargez la page si rien n’apparaît)*.
5. Sélectionnez la **dernière** requête `status` (`GET`, statut `200`).
6. Dans le panneau de droite, ouvrez **En-têtes (Headers)** → **En-têtes de requête (Request Headers)**.
7. Copiez la valeur de la ligne **`cookie:`** *(vérifiez qu’elle contient bien `imainternational=...`)*.

### Étape 2 : Ajouter l’intégration dans Home Assistant

1. Dans Home Assistant, allez dans **Paramètres → Appareils et services**.
2. Cliquez sur **+ Ajouter une intégration** et recherchez **IMA Protect**.
3. Collez votre en-tête `Cookie` dans le champ prévu.
4. Laissez l’intervalle de rafraîchissement par défaut (**`180` secondes**, soit 3 minutes) ou ajustez-le entre `60` et `3600` secondes, puis validez.

---

## Exemple de carte Tableau de bord (Lovelace)

Une fois configurée, ajoutez une carte **Panneau d’alarme** :

```yaml
type: alarm-panel
entity: alarm_control_panel.ima_protect
name: Alarme IMA Protect
states:
  - arm_home
  - arm_away
```

---

## Renouvellement de session et dépannage

- **Session expirée :** Home Assistant affichera automatiquement une réparation / notification **Reconfiguration requise** sur l’intégration IMA Protect. Cliquez dessus, reconnectez-vous sur `imaprotect.com` et collez le nouvel en-tête `Cookie`.
- **Tester la session depuis un terminal (sans Home Assistant) :**
  ```bash
  python3 scripts/test_connection.py
  ```
- **Consulter les logs dans Home Assistant :** allez dans **Paramètres → Système → Journaux** et filtrez sur `imaprotect`.

---

## Avertissement

Cette intégration est un projet communautaire indépendant, non affilié à IMA Protect. Utilisez un intervalle de rafraîchissement raisonnable (≥ 180 s) pour éviter de solliciter excessivement le portail.
