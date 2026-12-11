from geoplans5.domain.model import Projet, Exploitant
from geoplans5.services.journal import Historique, Commande

def test_annuler_refaire_et_journal():
    p = Projet("x"); h = Historique(p); e = Exploitant("GRDF", "GAZ")
    h.executer(Commande("ajouter_exploitant", lambda: p.exploitants.append(e),
                        lambda: p.exploitants.remove(e), {"nom": "GRDF"}))
    assert p.exploitants == [e]
    assert h.annuler() and p.exploitants == []
    assert h.refaire() and p.exploitants == [e]
    assert [o.commande for o in p.journal] == ["ajouter_exploitant", "annuler:ajouter_exploitant", "refaire:ajouter_exploitant"]
    assert not h.refaire()
