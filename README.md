# Lab 7 — Analyse de qualité avec SonarQube

Projet de Mohamed Reda Boujir, compte GitHub `whosredais`.

Ce dépôt suit le lab avec Maven, JUnit 5, JaCoCo et SonarQube Community Build. La dernière étape introduit volontairement une division par zéro, un mot de passe **fictif** en clair et des variables inutilisées. Un Quality Gate rouge sur cette version est un résultat pédagogique attendu.

## Démarrer l'instance locale

Prérequis : Docker Desktop démarré, Docker Compose, Maven et Java 21 pour le scanner. Le code Java est compilé pour Java 17.

```sh
docker compose up -d
docker compose ps
docker compose logs --tail=50 sonarqube
```

Ouvrir [SonarQube local](http://localhost:9000/dashboard?id=mon-app-qualite). Le port est lié uniquement à `127.0.0.1`. L'image officielle est fixée à `26.12.0.136340-community` et à son digest. H2 et la désactivation des vérifications Elasticsearch reprennent la configuration d'évaluation du lab ; cette configuration n'est pas destinée à un serveur de production.

Sur une instance neuve, `admin/admin` est le compte initial. Le script de préparation du lab change ce mot de passe, crée `mon-app-qualite` et génère un token d'analyse limité au projet, expirant après sept jours. Les accès locaux sont conservés chiffrés par Windows DPAPI dans le dossier de travail du lab, **hors de ce dépôt**. Le fichier `Afficher-acces-local.cmd` livré avec l'archive permet à l'utilisateur Windows de consulter ses accès localement. Ne pas publier les accès ni le fichier DPAPI.

Pour arrêter sans supprimer les analyses :

```sh
docker compose stop
```

Ne pas supprimer les volumes si l'on souhaite conserver les résultats.

## Construire, tester et mesurer la couverture

```sh
mvn -B clean verify
```

Le test initial `assertTrue(true)` est celui de l'énoncé. Il passe sans appeler `App` : JaCoCo montre donc une couverture de 0 %. Un build Maven vert ne garantit ni l'absence de défauts ni une couverture suffisante.

- Rapports JUnit : `target/surefire-reports/`.
- Rapport de couverture : `target/site/jacoco/index.html` et `jacoco.xml`.
- Binaire Java : `target/classes/`.

## Analyse locale

Dans PowerShell, saisir le token sans l'inscrire dans la ligne de commande :

```powershell
$secret = Read-Host 'Token SonarQube' -AsSecureString
$env:SONAR_TOKEN = [System.Net.NetworkCredential]::new('', $secret).Password
$env:SONAR_HOST_URL = 'http://localhost:9000'
mvn -B clean verify org.sonarsource.scanner.maven:sonar-maven-plugin:5.9.0.7382:sonar -Dsonar.qualitygate.wait=true
Remove-Item Env:\SONAR_TOKEN
```

Le scanner Maven est utilisé plutôt que d'installer une seconde distribution CLI. `sonar-project.properties` est fourni pour la CLI ; **le scanner Maven ne le lit pas automatiquement** : les paramètres correspondants sont aussi définis dans `pom.xml`.

## Quality Gates

La première analyse utilise le gate par défaut **Sonar way**. Son statut est observé, sans présumer qu'il sera rouge : les conditions sur le nouveau code et l'exception pour les petits changements peuvent laisser passer un petit projet malgré une couverture globale nulle.

Pour rendre la démonstration déterministe, l'étape finale active le gate personnalisé **Lab 7 - Couverture 80** avec une condition sur la couverture **globale** : au moins 80 %. Cela ne désactive pas les règles d'analyse et ne diminue pas un seuil existant : ce gate ajoute un contrôle pédagogique vérifiable sur ce petit exemple. Les problèmes détectés sont conservés séparément dans les rapports.

Le scanner attend le résultat avec `sonar.qualitygate.wait=true`. Si le gate est rouge, l'analyse est envoyée, mais la commande Maven et le job Actions échouent. Pour bloquer effectivement une fusion de PR, il faut en plus une règle de protection/ruleset avec un contrôle requis. Aucune protection de branche n'est prétendue configurée ici.

## GitHub Actions : deux modes explicites

[Consulter les exécutions](https://github.com/whosredais/mon-app-qualite/actions).

### Mode autonome exécuté par défaut

Le workflow `.github/workflows/sonarqube.yml` :

1. Compile et exécute les tests avec JaCoCo.
2. Sur un push de `main`, démarre sa propre instance SonarQube dans un service Docker du runner.
3. Initialise un mot de passe aléatoire et un token d'analyse temporaire, masqués par GitHub et conservés dans le dossier temporaire du runner.
4. Analyse et attend le Quality Gate ; conserve métriques, problèmes, hotspots et rapports comme artefacts, y compris lorsque le gate échoue.

Cette instance CI est distincte de l'instance locale ; ses tokens ne sont pas interchangeables. Elle est détruite à la fin du job. Les résultats CI se consultent donc dans les artefacts, tandis que le tableau de bord persistant est local.

Les noms des artefacts portent le numéro de tentative (`maven-reports-1`, `sonarqube-evidence-1`, etc.) pour conserver les tentatives séparées. Le mot de passe temporaire respecte systématiquement les catégories exigées par SonarQube. `scripts/analyze_ci.py` relance au plus deux fois une résolution Maven refusée avec HTTP 429 ; il ne relance jamais un Quality Gate rouge.

Les événements de l'énoncé sont conservés : pushes `main`/`develop` et PR vers `main`. Le build fonctionne pour ces événements ; l'analyse Community est limitée à `main`, car cette édition ne prend pas en charge l'analyse native de plusieurs branches et PR. Il ne faut pas présenter un simple build de PR comme une analyse SonarQube de cette PR.

### Mode instance externe et GitHub Secrets

L'étape du lab de stockage du token se fait dans **Settings → Secrets and variables → Actions → New repository secret**, avec le nom `SONAR_TOKEN`. La valeur est le token de l'instance SonarQube concernée, jamais un token fictif ni celui d'une autre instance.

Pour une instance effectivement accessible depuis GitHub :

1. Créer la variable Actions `SONAR_HOST_URL` avec son URL.
2. Enregistrer son token projet dans le secret `SONAR_TOKEN`.
3. Lancer **Run workflow**, branche `main`, choix `external`.

Le job externe injecte `${{ secrets.SONAR_TOKEN }}`. Il n'est pas exécuté par défaut. Le `localhost` du runner ne correspond pas au PC : renseigner `http://localhost:9000` ne donne pas accès à l'instance locale. Le lab ne publie pas cette instance sur Internet et n'installe pas de runner permanent sur le PC.

## Défauts intentionnels

`exemples/App-defauts.java.txt` regroupe les trois types de changements de l'énoncé au lieu d'écraser le fichier à chaque exemple. La version initiale reste dans l'historique.

- Division par zéro : défaut de fiabilité, observable également à l'exécution.
- `password = "admin123"` : valeur fictive. Selon les règles actives, SonarQube peut la classer comme Security Hotspot ; un hotspot n'est pas automatiquement une vulnérabilité confirmée.
- Variables inutilisées : problèmes de maintenabilité.
- Aucun test du comportement ajouté : couverture toujours nulle.

Les nombres exacts, les règles et le statut du gate sont relevés après analyse ; ils ne sont pas inventés à partir du texte de l'énoncé.

Sur la version installée, le profil par défaut `Sonar way core` n'a signalé aucun problème sur le premier exemple. Pour la seconde analyse, le profil `Lab 7 Java` hérite de ce profil et active explicitement `java:S1481`, `java:S106`, `java:S2068`, `java:S6437` et `java:S9344`. La règle historique `java:S3518` n'est pas disponible dans cette distribution : la division par zéro est donc également vérifiée à l'exécution. Un défaut complémentaire `valeur & 0` permet d'observer une règle de fiabilité disponible. Le simple affichage de la chaîne `password` n'a pas déclenché de règle de sécurité dans la version testée ; un objet `PasswordAuthentication` factice avec la même valeur en clair ajoute un contexte d'authentification, sans contacter aucun service. Ces adaptations sont propres à la version réellement installée.

## Références

- [SonarScanner pour Maven](https://docs.sonarsource.com/sonarqube-community-build/analyzing-source-code/scanners/sonarscanner-for-maven)
- [Couverture Java avec JaCoCo](https://docs.sonarsource.com/sonarqube-community-build/analyzing-source-code/test-coverage/java-test-coverage)
- [Intégration GitHub Actions Community](https://docs.sonarsource.com/sonarqube-community-build/devops-platform-integration/github-integration/adding-analysis-to-github-actions-workflow)
- [Quality Gate et petits changements](https://docs.sonarsource.com/sonarqube-community-build/project-administration/adjusting-analysis/changing-quality-gate-and-fudge-factor)

La publication du dépôt est réalisée par le connecteur GitHub. Aucun `git push` natif local n'est prétendu exécuté. Le quiz n'est pas ouvert ni soumis.
