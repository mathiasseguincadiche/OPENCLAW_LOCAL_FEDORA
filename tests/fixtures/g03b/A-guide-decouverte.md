# Guide de découverte — L'atelier IA local

Ce guide **fictif** présente l'atelier pas à pas, pour une personne qui
découvre l'administration d'un poste Linux. Chaque notion est expliquée
*avant* d'être utilisée. Pour aller directement à la pratique, voir
[le premier exercice](#premier-exercice-démarrer-le-service).

## Ce que vous allez apprendre

1. Ce qu'est un **service** et pourquoi il tourne en arrière-plan.
2. Comment lire l'état d'un service avec `systemctl status`.
3. Comment diagnostiquer une panne simple :
   - lire les journaux ;
   - vérifier le port d'écoute ;
   - relancer le service *seulement* après le diagnostic.
4. Où trouver de l'aide : [le glossaire](#glossaire).

## Vocabulaire de base

Un **service** est un programme lancé par `systemd` au démarrage. Le mot
*démon* désigne la même chose. Un **port** est un numéro d'écoute réseau :
le service Ollama écoute par défaut sur `127.0.0.1:11434`.

> **À retenir :** un service arrêté n'est pas forcément en panne. Vérifiez
> d'abord s'il a été *désactivé volontairement*.

## Premier exercice : démarrer le service

Le service **Ollama** doit être démarré avec `systemctl start ollama` avant
de consulter [la procédure de diagnostic](#diagnostic).

```bash
sudo systemctl start ollama
systemctl status ollama --no-pager
```

Résultat attendu : la ligne `Active:` indique `active (running)`.

## Diagnostic

Si le service ne démarre pas, suivez cet ordre :

1. Lire les dernières lignes du journal :

   ```bash
   journalctl -u ollama -n 50 --no-pager
   ```

2. Vérifier que le port n'est pas déjà occupé :

   ```bash
   ss -ltnp | grep 11434
   ```

   Si une autre application l'utilise, arrêtez-la d'abord.

3. Relancer, puis revenir à [l'exercice](#premier-exercice-démarrer-le-service).

## Aller plus loin

- **Automatiser** le démarrage : `sudo systemctl enable ollama`.
- **Observer** la mémoire : `free -h`, puis `top`.
  - Dans `top`, la touche `M` trie par mémoire.
  - La touche `q` quitte.
- Relire [le vocabulaire](#vocabulaire-de-base) si un terme reste flou.

## Glossaire

| Terme | Définition |
|---|---|
| Service | Programme lancé et surveillé par `systemd`. |
| Port | Numéro d'écoute réseau, par exemple **11434**. |
| Journal | Historique des messages, consultable avec `journalctl`. |
