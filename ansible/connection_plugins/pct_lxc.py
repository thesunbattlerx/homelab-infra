# pct_lxc : community.proxmox.proxmox_pct_remote, en deux fois moins cher pour les nœuds.
#   1. « lxc-attach » au lieu de « pct exec » : pct est un programme Perl qui charge toute la pile Proxmox à
#      chaque appel (≈ 1,9 s de CPU mesurée sur pxe-01, 31/10/2026) ; lxc-attach fait la même chose (pct exec
#      appelle lui-même « lxc-attach -n <id> --keep-env -- … ») en ≈ 0,05 s.
#   2. pipelining : le module Python passe par l'entrée standard → 1 appel par tâche au lieu de 5
#      (mkdir tmp, copie, chmod, exécution, rm). Le greffon d'origine le supporte mais ne le déclare pas.
# Mêmes options et variables que l'original (ansible_host, proxmox_vmid, ansible_user…). DOCUMENTATION est lu à
# l'exécution (options OK) ; seul « ansible-doc » ne sait pas l'afficher (il lit le fichier sans l'exécuter).
# shortcut: s'appuie sur _build_pct_command (interne à community.proxmox 2.1.0) ; si une version future le
# renomme, l'échec est immédiat (AttributeError) → revenir à community.proxmox.proxmox_pct_remote dans group_vars/lxc.yml.
from ansible_collections.community.proxmox.plugins.connection.proxmox_pct_remote import (  # noqa: F401
    DOCUMENTATION as _DOC,
    Connection as _PctRemote,
)

DOCUMENTATION = _DOC.replace("name: proxmox_pct_remote", "name: pct_lxc", 1)


class Connection(_PctRemote):
    transport = "pct_lxc"
    has_pipelining = True

    def _build_pct_command(self, cmd):
        pct = super()._build_pct_command(cmd)
        assert "/usr/sbin/pct exec " in pct, pct  # forme attendue : [become] /usr/sbin/pct exec <id> -- <cmd>
        return pct.replace("/usr/sbin/pct exec ", "/usr/bin/lxc-attach --keep-env -n ", 1)
