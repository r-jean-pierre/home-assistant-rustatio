# AGENTS.md — Intégration Home Assistant Rustatio

## Périmètre et méthode

- Ce dépôt, `r-jean-pierre/home-assistant-rustatio`, contient l’intégration HACS. L’App Home Assistant est maintenue séparément dans `r-jean-pierre/home-assistant-rustatio-app`. Le workflow `Validate` de l’intégration et ses incidents relèvent de ce dépôt.
- Avant chaque intervention, lire le `AGENTS.md` du dépôt cible et vérifier le répertoire courant, la racine Git, l’URL d’`origin`, la branche, le HEAD et les modifications locales. Vérifier l’état distant avant une modification et distinguer les branches, fichiers, workflows, versions et publications des deux dépôts.
- Travailler avec autonomie et économie de temps et de ressources. Préférer un diff minimal et des contrôles ciblés. Réutiliser les investigations, validations, clones et environnements existants. Installer des outils ou dépendances uniquement si une nécessité technique est établie.
- Préserver les fichiers, modifications, environnements et données privées de l’utilisateur. Toute opération de commit, push, fusion, tag, publication ou modification de la production requiert une autorisation explicite adaptée.
- Mettre à jour le `AGENTS.md` du dépôt concerné avec les décisions durables, contraintes, incompatibilités et procédures validées. Garder les règles communes dans les deux dépôts et les connaissances spécifiques dans le dépôt concerné. Préférer des consignes synthétiques, vérifiées et directement applicables à un journal chronologique.

## Validation

- Les noms des contrôles CI obligatoires doivent rester stables et indépendants des versions des dépendances afin d’éviter les blocages liés aux protections de branche lors des mises à jour.
- GitHub Actions est la référence pour les builds, tests automatisés et validations. Consulter en priorité les résultats et journaux des workflows. Réserver Windows à l’édition, à Git et aux contrôles légers, scripts ciblés et benchmarks qui apportent une preuve supplémentaire.
- Éviter de reproduire localement les builds et suites automatisés sur GitHub ou de contourner les incompatibilités Windows de Home Assistant. Garder WSL, Docker, les nouvelles VM et les nouveaux environnements Linux hors du parcours de validation local. Si une validation Linux locale complète devient indispensable, expliquer pourquoi pour que l’utilisateur puisse la réaliser dans VirtualBox.
- Pour un changement du harness, conserver les assertions, les fixtures et le seuil de couverture défini dans `Validate`. Vérifier les dépendances, les tests avec couverture, Hassfest et HACS à partir des résultats de CI. Le job de compatibilité future est non bloquant.
- Le harness officiel Home Assistant 2026.12.3 importe `fcntl`, indisponible sur Windows. Utiliser le runner Linux du workflow Validate pour ce contrôle.

- Le job principal épingle le harness officiel avec l’extra Bluetooth pour aligner les dépendances des fixtures automatiques. Exécuter pip check après résolution et conserver le seuil de couverture de 90 %. Le job prospectif suit la dernière version stable disponible.

## Contrat et publication

- Préserver les contrats de `/api/instances/summary` et `/api/watch/status`, les enveloppes JSON, le bearer optionnel, les états et les unités.
- Une modification de CI seule ne justifie une release HACS que si un besoin de publication est établi.
