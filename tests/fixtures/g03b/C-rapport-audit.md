# Rapport d'audit — Poste d'administration fictif

## Synthèse

L'audit **fictif** d'un poste d'administration relève quatre constats. Deux
sont *majeurs*. Les recommandations correspondantes figurent dans
[la section Recommandations](#recommandations).

| Constat | Criticité | Recommandation |
|---|---|---|
| C1 — Mises à jour en retard | **Majeur** | [R1](#r1-appliquer-les-mises-à-jour) |
| C2 — Pare-feu désactivé | **Majeur** | [R2](#r2-réactiver-le-pare-feu) |
| C3 — Journaux non conservés | Mineur | [R3](#r3-conserver-les-journaux) |
| C4 — Documentation incomplète | Observation | [R4](#r4-compléter-la-documentation) |

## Constats

### C1 — Mises à jour en retard

Le poste n'a pas reçu de mise à jour depuis **47 jours**. La commande
`dnf check-update` liste 112 paquets, dont le noyau.

Recommandation : [R1](#r1-appliquer-les-mises-à-jour).

### C2 — Pare-feu désactivé

Le service `firewalld` est *arrêté* et *désactivé* :

```bash
systemctl is-enabled firewalld
systemctl is-active firewalld
```

Recommandation : [R2](#r2-réactiver-le-pare-feu).

### C3 — Journaux non conservés

Le journal système est volatil (`Storage=volatile`) : il est perdu au
redémarrage. Recommandation : [R3](#r3-conserver-les-journaux).

### C4 — Documentation incomplète

La fiche du poste ne mentionne ni son rôle ni son responsable fonctionnel.
Recommandation : [R4](#r4-compléter-la-documentation).

## Recommandations

### R1 — Appliquer les mises à jour

1. Planifier une fenêtre de maintenance.
2. Appliquer les mises à jour, puis redémarrer :

   ```bash
   sudo dnf upgrade --refresh -y
   sudo systemctl reboot
   ```

3. Vérifier la version du noyau avec `uname -r`.

Constat d'origine : [C1](#c1-mises-à-jour-en-retard).

### R2 — Réactiver le pare-feu

```bash
sudo systemctl enable --now firewalld
sudo firewall-cmd --get-active-zones
```

Constat d'origine : [C2](#c2-pare-feu-désactivé).

### R3 — Conserver les journaux

Passer `Storage=persistent` dans `/etc/systemd/journald.conf`, puis
redémarrer `systemd-journald`. Constat d'origine :
[C3](#c3-journaux-non-conservés).

### R4 — Compléter la documentation

- Ajouter le **rôle** du poste.
- Ajouter le *responsable fonctionnel* (fonction, pas de nom).
- Dater la fiche.

Constat d'origine : [C4](#c4-documentation-incomplète).

## Annexes

### Annexe A — Méthode

L'audit s'appuie sur une lecture de configuration, sans test d'intrusion.

### Annexe B — Échelle de criticité

| Niveau | Signification |
|---|---|
| Bloquant | Empêche l'exploitation sûre |
| Majeur | Risque élevé, à traiter sous 30 jours |
| Mineur | Risque limité |
| Observation | Amélioration recommandée |
