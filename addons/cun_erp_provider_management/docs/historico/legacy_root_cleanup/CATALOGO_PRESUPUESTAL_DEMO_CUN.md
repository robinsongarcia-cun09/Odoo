# Catálogo presupuestal CUN — simulación local

## Objetivo

Preparar datos de prueba suficientes para continuar el CPE-FO02 sin afirmar
que los códigos o nombres de esta simulación sean el catálogo oficial de CUN.

La evidencia suministrada define la estructura del código:

```text
[VICERRECTORÍA + ÁREA]-[PROYECTO]-[GRUPO]-[AÑO]-[NÚMERO DE REGISTRO]
```

Ejemplo de la guía:

```text
PACI-101-5195-2026-000053
```

Ejemplo observado en el CPE-FO02:

```text
CSCM-112-5195-2026-281016
```

## Lo que SÍ está soportado por la evidencia

```text
Vicerrectoría
Área
Proyecto
Grupo
Año
Número de registro
```

El grupo corresponde a los primeros cuatro dígitos de la cuenta contable
según la guía visual.

## Lo que NO se debe inventar

La evidencia no define oficialmente:

```text
- nombre real correspondiente a CS;
- nombre real correspondiente a CM;
- nombre real correspondiente a PA;
- nombre real correspondiente a CI;
- definición oficial de Fondo;
- definición oficial de Función;
- definición oficial de Rubro;
- definición oficial de Secuencia;
- política oficial de reinicio del número de registro.
```

Por eso los catálogos locales se etiquetan como DEMO.

## Registros demo propuestos

### Vicerrectorías presupuestales

```text
CS | Vicerrectoría Demo CS
PA | Vicerrectoría Demo PA
```

### Áreas presupuestales

```text
CM | Área Demo CM | Vicerrectoría CS
CI | Área Demo CI | Vicerrectoría PA
```

### Proyectos presupuestales

```text
101 | Proyecto Presupuestal 101 Demo
112 | Proyecto Presupuestal 112 Demo
```

### Grupos

```text
5195 | Grupo 5195 Demo
```

### Códigos presupuestales de referencia

```text
PACI-101-5195-2026-000053
CSCM-112-5195-2026-281016
```

Estos dos códigos se crean como registros de referencia, NO como afirmación de
significado oficial.

## Centro de costo

El Centro de costo sí se simula con Odoo estándar:

```text
Plan analítico:
Centros de costo CUN Demo

Cuentas analíticas:
Bogotá - CPE-FO02 Demo
Medellín - CPE-FO02 Demo
Barranquilla - CPE-FO02 Demo
Montería - CPE-FO02 Demo
Neiva - CPE-FO02 Demo
Santa Marta - CPE-FO02 Demo
Sincelejo - CPE-FO02 Demo
Ibagué - CPE-FO02 Demo
```

## Política para esta fase

```text
Centro de costo
→ account.analytic.account

Código presupuestal
→ catálogo CUN estructurado (futuro desarrollo del addon)

Fondo
Función
Rubro
Secuencia
→ datos CPE independientes hasta contar con definición oficial

Presupuesto aprobado
→ autorización/control
→ NO precio de compra
```

## Importante para producción

Los registros DEMO no deben cargarse desde `__manifest__.py`.

El futuro catálogo productivo será administrable desde pantalla y podrá
reemplazarse por el catálogo oficial sin modificar el código del flujo.
