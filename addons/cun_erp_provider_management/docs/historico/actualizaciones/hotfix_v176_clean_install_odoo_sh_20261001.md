# v176 — Clean install Odoo.sh

Versión: `19.0.8.19.36`

- Se elimina la herencia frágil del QWeb de `account_payment`.
- `account_payment` pasa a ser opcional.
- Se agrega `website` como dependencia explícita.
- Se importa `res_partner_bank.py`.
- Los menús obsoletos ya no se crean en instalaciones nuevas.
- Los templates históricos v154/v156/v157 ya no se cargan.
- La migración v176 limpia artefactos antiguos solo en upgrades.
- Se incluye `tools/validate_clean_install.py`.
