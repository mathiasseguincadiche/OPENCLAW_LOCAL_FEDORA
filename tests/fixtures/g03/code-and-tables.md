# Échantillon fictif — Blocs de code et tableaux techniques

Échantillon **fictif** préparé à la main pour G03-1a : il ne décrit aucun système
réel. Accents et symboles : « éèêàçôœ », ÉTÉ, ≤ ≥ ≠ ± ° → ← ✓ ✗ µs, 25 €, 1–2 — fin…

## Bash : ligne longue et continuation

```bash
#!/usr/bin/env bash
set -euo pipefail
sudo podman run --rm --name verif-sauvegarde --network none --read-only --security-opt no-new-privileges --volume /srv/sauvegardes:/data:ro,Z registry.lab.exemple/outils/verif:1.4.2 --check --format json --output /dev/stdout
for host in srv-web-01 srv-web-02; do
    if ! ssh -o BatchMode=yes "$host" 'systemctl is-active --quiet nginx'; then
        echo "[$host] nginx inactif" >&2
    fi
done
```

## Python : indentation imbriquée

```python
def verifier(inventaire: dict[str, list[str]]) -> list[str]:
    erreurs = []
    for groupe, hotes in inventaire.items():
        for hote in hotes:
            if not hote.endswith(".lab.exemple"):
                erreurs.append(f"{groupe}: nom non qualifié {hote!r} — corriger l'inventaire avant tout déploiement automatisé")
    return erreurs
```

## YAML et Ansible

```yaml
- name: Configurer le service web
  hosts: web
  become: true
  tasks:
    - name: Installer nginx
      ansible.builtin.dnf:
        name: nginx
        state: present
    - name: Déployer la configuration
      ansible.builtin.template:
        src: templates/nginx.conf.j2
        dest: /etc/nginx/nginx.conf
        validate: /usr/sbin/nginx -t -c %s
      notify: Redémarrer nginx
```

## Terraform

```hcl
resource "libvirt_domain" "web" {
  count  = 2
  name   = "srv-web-${count.index + 1}"
  memory = 2048
  network_interface {
    network_name   = "lab-services"
    addresses      = ["192.168.20.${15 + count.index}"]
    wait_for_lease = false
  }
}
```

## Makefile : tabulations

```make
verifier:
	ansible-playbook -i inventaire.ini site.yml --check --diff
	@echo "contrôle terminé"
```

## Inventaire long (bloc sur plusieurs pages)

```ini
[web]
    web-01.lab.exemple ansible_host=192.168.20.101 role=web zone=dmz-1
    web-02.lab.exemple ansible_host=192.168.20.102 role=web zone=dmz-0
    web-03.lab.exemple ansible_host=192.168.20.103 role=web zone=dmz-1
    web-04.lab.exemple ansible_host=192.168.20.104 role=web zone=dmz-0
    web-05.lab.exemple ansible_host=192.168.20.105 role=web zone=dmz-1
    web-06.lab.exemple ansible_host=192.168.20.106 role=web zone=dmz-0
    web-07.lab.exemple ansible_host=192.168.20.107 role=web zone=dmz-1
    web-08.lab.exemple ansible_host=192.168.20.108 role=web zone=dmz-0
    web-09.lab.exemple ansible_host=192.168.20.109 role=web zone=dmz-1
    web-10.lab.exemple ansible_host=192.168.20.110 role=web zone=dmz-0
    web-11.lab.exemple ansible_host=192.168.20.111 role=web zone=dmz-1
    web-12.lab.exemple ansible_host=192.168.20.112 role=web zone=dmz-0
    web-13.lab.exemple ansible_host=192.168.20.113 role=web zone=dmz-1
    web-14.lab.exemple ansible_host=192.168.20.114 role=web zone=dmz-0
    web-15.lab.exemple ansible_host=192.168.20.115 role=web zone=dmz-1
    web-16.lab.exemple ansible_host=192.168.20.116 role=web zone=dmz-0
    web-17.lab.exemple ansible_host=192.168.20.117 role=web zone=dmz-1
    web-18.lab.exemple ansible_host=192.168.20.118 role=web zone=dmz-0
    web-19.lab.exemple ansible_host=192.168.20.119 role=web zone=dmz-1
    web-20.lab.exemple ansible_host=192.168.20.120 role=web zone=dmz-0
    web-21.lab.exemple ansible_host=192.168.20.121 role=web zone=dmz-1
    web-22.lab.exemple ansible_host=192.168.20.122 role=web zone=dmz-0
    web-23.lab.exemple ansible_host=192.168.20.123 role=web zone=dmz-1
    web-24.lab.exemple ansible_host=192.168.20.124 role=web zone=dmz-0
    web-25.lab.exemple ansible_host=192.168.20.125 role=web zone=dmz-1
    web-26.lab.exemple ansible_host=192.168.20.126 role=web zone=dmz-0
    web-27.lab.exemple ansible_host=192.168.20.127 role=web zone=dmz-1
    web-28.lab.exemple ansible_host=192.168.20.128 role=web zone=dmz-0
    web-29.lab.exemple ansible_host=192.168.20.129 role=web zone=dmz-1
    web-30.lab.exemple ansible_host=192.168.20.130 role=web zone=dmz-0
    web-31.lab.exemple ansible_host=192.168.20.131 role=web zone=dmz-1
    web-32.lab.exemple ansible_host=192.168.20.132 role=web zone=dmz-0
    web-33.lab.exemple ansible_host=192.168.20.133 role=web zone=dmz-1
    web-34.lab.exemple ansible_host=192.168.20.134 role=web zone=dmz-0
    web-35.lab.exemple ansible_host=192.168.20.135 role=web zone=dmz-1
    web-36.lab.exemple ansible_host=192.168.20.136 role=web zone=dmz-0
    web-37.lab.exemple ansible_host=192.168.20.137 role=web zone=dmz-1
    web-38.lab.exemple ansible_host=192.168.20.138 role=web zone=dmz-0
    web-39.lab.exemple ansible_host=192.168.20.139 role=web zone=dmz-1
    web-40.lab.exemple ansible_host=192.168.20.140 role=web zone=dmz-0
    web-41.lab.exemple ansible_host=192.168.20.141 role=web zone=dmz-1
    web-42.lab.exemple ansible_host=192.168.20.142 role=web zone=dmz-0
    web-43.lab.exemple ansible_host=192.168.20.143 role=web zone=dmz-1
    web-44.lab.exemple ansible_host=192.168.20.144 role=web zone=dmz-0
    web-45.lab.exemple ansible_host=192.168.20.145 role=web zone=dmz-1
    web-46.lab.exemple ansible_host=192.168.20.146 role=web zone=dmz-0
    web-47.lab.exemple ansible_host=192.168.20.147 role=web zone=dmz-1
    web-48.lab.exemple ansible_host=192.168.20.148 role=web zone=dmz-0
    web-49.lab.exemple ansible_host=192.168.20.149 role=web zone=dmz-1
    web-50.lab.exemple ansible_host=192.168.20.150 role=web zone=dmz-0
    web-51.lab.exemple ansible_host=192.168.20.151 role=web zone=dmz-1
    web-52.lab.exemple ansible_host=192.168.20.152 role=web zone=dmz-0
    web-53.lab.exemple ansible_host=192.168.20.153 role=web zone=dmz-1
    web-54.lab.exemple ansible_host=192.168.20.154 role=web zone=dmz-0
    web-55.lab.exemple ansible_host=192.168.20.155 role=web zone=dmz-1
    web-56.lab.exemple ansible_host=192.168.20.156 role=web zone=dmz-0
    web-57.lab.exemple ansible_host=192.168.20.157 role=web zone=dmz-1
    web-58.lab.exemple ansible_host=192.168.20.158 role=web zone=dmz-0
    web-59.lab.exemple ansible_host=192.168.20.159 role=web zone=dmz-1
    web-60.lab.exemple ansible_host=192.168.20.160 role=web zone=dmz-0
    web-61.lab.exemple ansible_host=192.168.20.161 role=web zone=dmz-1
    web-62.lab.exemple ansible_host=192.168.20.162 role=web zone=dmz-0
    web-63.lab.exemple ansible_host=192.168.20.163 role=web zone=dmz-1
    web-64.lab.exemple ansible_host=192.168.20.164 role=web zone=dmz-0
    web-65.lab.exemple ansible_host=192.168.20.165 role=web zone=dmz-1
    web-66.lab.exemple ansible_host=192.168.20.166 role=web zone=dmz-0
    web-67.lab.exemple ansible_host=192.168.20.167 role=web zone=dmz-1
    web-68.lab.exemple ansible_host=192.168.20.168 role=web zone=dmz-0
    web-69.lab.exemple ansible_host=192.168.20.169 role=web zone=dmz-1
    web-70.lab.exemple ansible_host=192.168.20.170 role=web zone=dmz-0
    web-71.lab.exemple ansible_host=192.168.20.171 role=web zone=dmz-1
    web-72.lab.exemple ansible_host=192.168.20.172 role=web zone=dmz-0
    web-73.lab.exemple ansible_host=192.168.20.173 role=web zone=dmz-1
    web-74.lab.exemple ansible_host=192.168.20.174 role=web zone=dmz-0
    web-75.lab.exemple ansible_host=192.168.20.175 role=web zone=dmz-1
    web-76.lab.exemple ansible_host=192.168.20.176 role=web zone=dmz-0
    web-77.lab.exemple ansible_host=192.168.20.177 role=web zone=dmz-1
    web-78.lab.exemple ansible_host=192.168.20.178 role=web zone=dmz-0
    web-79.lab.exemple ansible_host=192.168.20.179 role=web zone=dmz-1
    web-80.lab.exemple ansible_host=192.168.20.180 role=web zone=dmz-0
    web-81.lab.exemple ansible_host=192.168.20.181 role=web zone=dmz-1
    web-82.lab.exemple ansible_host=192.168.20.182 role=web zone=dmz-0
    web-83.lab.exemple ansible_host=192.168.20.183 role=web zone=dmz-1
    web-84.lab.exemple ansible_host=192.168.20.184 role=web zone=dmz-0
    web-85.lab.exemple ansible_host=192.168.20.185 role=web zone=dmz-1
    web-86.lab.exemple ansible_host=192.168.20.186 role=web zone=dmz-0
    web-87.lab.exemple ansible_host=192.168.20.187 role=web zone=dmz-1
    web-88.lab.exemple ansible_host=192.168.20.188 role=web zone=dmz-0
    web-89.lab.exemple ansible_host=192.168.20.189 role=web zone=dmz-1
    web-90.lab.exemple ansible_host=192.168.20.190 role=web zone=dmz-0
    web-91.lab.exemple ansible_host=192.168.20.191 role=web zone=dmz-1
    web-92.lab.exemple ansible_host=192.168.20.192 role=web zone=dmz-0
    web-93.lab.exemple ansible_host=192.168.20.193 role=web zone=dmz-1
    web-94.lab.exemple ansible_host=192.168.20.194 role=web zone=dmz-0
    web-95.lab.exemple ansible_host=192.168.20.195 role=web zone=dmz-1
    web-96.lab.exemple ansible_host=192.168.20.196 role=web zone=dmz-0
    web-97.lab.exemple ansible_host=192.168.20.197 role=web zone=dmz-1
    web-98.lab.exemple ansible_host=192.168.20.198 role=web zone=dmz-0
    web-99.lab.exemple ansible_host=192.168.20.199 role=web zone=dmz-1
    web-100.lab.exemple ansible_host=192.168.20.200 role=web zone=dmz-0
    web-101.lab.exemple ansible_host=192.168.20.201 role=web zone=dmz-1
    web-102.lab.exemple ansible_host=192.168.20.202 role=web zone=dmz-0
    web-103.lab.exemple ansible_host=192.168.20.203 role=web zone=dmz-1
    web-104.lab.exemple ansible_host=192.168.20.204 role=web zone=dmz-0
    web-105.lab.exemple ansible_host=192.168.20.205 role=web zone=dmz-1
    web-106.lab.exemple ansible_host=192.168.20.206 role=web zone=dmz-0
    web-107.lab.exemple ansible_host=192.168.20.207 role=web zone=dmz-1
    web-108.lab.exemple ansible_host=192.168.20.208 role=web zone=dmz-0
    web-109.lab.exemple ansible_host=192.168.20.209 role=web zone=dmz-1
    web-110.lab.exemple ansible_host=192.168.20.210 role=web zone=dmz-0
    web-111.lab.exemple ansible_host=192.168.20.211 role=web zone=dmz-1
    web-112.lab.exemple ansible_host=192.168.20.212 role=web zone=dmz-0
    web-113.lab.exemple ansible_host=192.168.20.213 role=web zone=dmz-1
    web-114.lab.exemple ansible_host=192.168.20.214 role=web zone=dmz-0
    web-115.lab.exemple ansible_host=192.168.20.215 role=web zone=dmz-1
    web-116.lab.exemple ansible_host=192.168.20.216 role=web zone=dmz-0
    web-117.lab.exemple ansible_host=192.168.20.217 role=web zone=dmz-1
    web-118.lab.exemple ansible_host=192.168.20.218 role=web zone=dmz-0
    web-119.lab.exemple ansible_host=192.168.20.219 role=web zone=dmz-1
    web-120.lab.exemple ansible_host=192.168.20.220 role=web zone=dmz-0
```

## Tableau à cellules longues

| Contrôle | Description | Preuve |
| --- | --- | --- |
| Cohérence | Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine.  | Journal signé |
| Sauvegarde | Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine. Le contrôle de cohérence compare la configuration déclarée dans l'inventaire avec l'état observé sur l'hôte ; toute divergence est consignée avec la date, l'opérateur et la commande exécutée, puis soumise à validation humaine.  | Rapport de restauration |

## Tableau multipage (en-tête répété)

| Hôte | Adresse | Réseau | État |
| --- | --- | --- | --- |
| srv-01 | 192.168.20.11/24 | VLAN 21 | Vérifié |
| srv-02 | 192.168.20.12/24 | VLAN 22 | Vérifié |
| srv-03 | 192.168.20.13/24 | VLAN 20 | Vérifié |
| srv-04 | 192.168.20.14/24 | VLAN 21 | Non vérifié |
| srv-05 | 192.168.20.15/24 | VLAN 22 | Vérifié |
| srv-06 | 192.168.20.16/24 | VLAN 20 | Vérifié |
| srv-07 | 192.168.20.17/24 | VLAN 21 | Vérifié |
| srv-08 | 192.168.20.18/24 | VLAN 22 | Non vérifié |
| srv-09 | 192.168.20.19/24 | VLAN 20 | Vérifié |
| srv-10 | 192.168.20.20/24 | VLAN 21 | Vérifié |
| srv-11 | 192.168.20.21/24 | VLAN 22 | Vérifié |
| srv-12 | 192.168.20.22/24 | VLAN 20 | Non vérifié |
| srv-13 | 192.168.20.23/24 | VLAN 21 | Vérifié |
| srv-14 | 192.168.20.24/24 | VLAN 22 | Vérifié |
| srv-15 | 192.168.20.25/24 | VLAN 20 | Vérifié |
| srv-16 | 192.168.20.26/24 | VLAN 21 | Non vérifié |
| srv-17 | 192.168.20.27/24 | VLAN 22 | Vérifié |
| srv-18 | 192.168.20.28/24 | VLAN 20 | Vérifié |
| srv-19 | 192.168.20.29/24 | VLAN 21 | Vérifié |
| srv-20 | 192.168.20.30/24 | VLAN 22 | Non vérifié |
| srv-21 | 192.168.20.31/24 | VLAN 20 | Vérifié |
| srv-22 | 192.168.20.32/24 | VLAN 21 | Vérifié |
| srv-23 | 192.168.20.33/24 | VLAN 22 | Vérifié |
| srv-24 | 192.168.20.34/24 | VLAN 20 | Non vérifié |
| srv-25 | 192.168.20.35/24 | VLAN 21 | Vérifié |
| srv-26 | 192.168.20.36/24 | VLAN 22 | Vérifié |
| srv-27 | 192.168.20.37/24 | VLAN 20 | Vérifié |
| srv-28 | 192.168.20.38/24 | VLAN 21 | Non vérifié |
| srv-29 | 192.168.20.39/24 | VLAN 22 | Vérifié |
| srv-30 | 192.168.20.40/24 | VLAN 20 | Vérifié |
| srv-31 | 192.168.20.41/24 | VLAN 21 | Vérifié |
| srv-32 | 192.168.20.42/24 | VLAN 22 | Non vérifié |
| srv-33 | 192.168.20.43/24 | VLAN 20 | Vérifié |
| srv-34 | 192.168.20.44/24 | VLAN 21 | Vérifié |
| srv-35 | 192.168.20.45/24 | VLAN 22 | Vérifié |
| srv-36 | 192.168.20.46/24 | VLAN 20 | Non vérifié |
| srv-37 | 192.168.20.47/24 | VLAN 21 | Vérifié |
| srv-38 | 192.168.20.48/24 | VLAN 22 | Vérifié |
| srv-39 | 192.168.20.49/24 | VLAN 20 | Vérifié |
| srv-40 | 192.168.20.50/24 | VLAN 21 | Non vérifié |
| srv-41 | 192.168.20.51/24 | VLAN 22 | Vérifié |
| srv-42 | 192.168.20.52/24 | VLAN 20 | Vérifié |
| srv-43 | 192.168.20.53/24 | VLAN 21 | Vérifié |
| srv-44 | 192.168.20.54/24 | VLAN 22 | Non vérifié |
| srv-45 | 192.168.20.55/24 | VLAN 20 | Vérifié |
| srv-46 | 192.168.20.56/24 | VLAN 21 | Vérifié |
| srv-47 | 192.168.20.57/24 | VLAN 22 | Vérifié |
| srv-48 | 192.168.20.58/24 | VLAN 20 | Non vérifié |
| srv-49 | 192.168.20.59/24 | VLAN 21 | Vérifié |
| srv-50 | 192.168.20.60/24 | VLAN 22 | Vérifié |
| srv-51 | 192.168.20.61/24 | VLAN 20 | Vérifié |
| srv-52 | 192.168.20.62/24 | VLAN 21 | Non vérifié |
| srv-53 | 192.168.20.63/24 | VLAN 22 | Vérifié |
| srv-54 | 192.168.20.64/24 | VLAN 20 | Vérifié |
| srv-55 | 192.168.20.65/24 | VLAN 21 | Vérifié |
| srv-56 | 192.168.20.66/24 | VLAN 22 | Non vérifié |
| srv-57 | 192.168.20.67/24 | VLAN 20 | Vérifié |
| srv-58 | 192.168.20.68/24 | VLAN 21 | Vérifié |
| srv-59 | 192.168.20.69/24 | VLAN 22 | Vérifié |
| srv-60 | 192.168.20.70/24 | VLAN 20 | Non vérifié |
