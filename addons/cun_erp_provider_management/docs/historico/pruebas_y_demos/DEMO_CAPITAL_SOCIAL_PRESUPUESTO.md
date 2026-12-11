# Demo Capital Social + códigos presupuestales

## Propósito

Amarrar el ejemplo presupuestal al organigrama estándar de Odoo sin afirmar
que los códigos demo sean el catálogo oficial CUN.

## Organigrama demo

```text
Presidencia
└── Vicerrectoría de Capital Social - DEMO
    └── Área CM Capital Social - DEMO
        ├── Director Área CM Capital Social Demo
        ├── Profesional Capital Social 1 Demo
        └── Profesional Capital Social 2 Demo
```

Gerencia:

```text
Vicerrectoría de Capital Social - DEMO
→ Vicerrector(a) Capital Social Demo CUN

Área CM Capital Social - DEMO
→ Director Área CM Capital Social Demo CUN
```

Jerarquía de empleados:

```text
Presidente Demo CUN
→ Vicerrector(a) Capital Social Demo CUN
→ Director Área CM Capital Social Demo CUN
→ Profesionales
```

## Nomenclatura presupuestal demo

```text
Vicerrectoría:
CS
→ Vicerrectoría de Capital Social - DEMO

Área:
CM
→ Área CM Capital Social - DEMO

Bloque:
CS + CM = CSCM
```

`CM` se utiliza porque aparece en el código de referencia entregado, pero su
significado institucional real NO se afirma.

## Proyectos demo

```text
112 | Proyecto 112 - Eventos y Logística Demo
113 | Proyecto 113 - Bienestar Regional Demo
114 | Proyecto 114 - Actividades Institucionales Demo
```

## Grupo

```text
5195 | Grupo 5195 Demo
```

## Códigos ejemplo

```text
CSCM-112-5195-2026-281016
CSCM-113-5195-2026-281017
CSCM-114-5195-2026-281018
```

Son datos de simulación.

Después de esos ejemplos, el consecutivo local debe quedar preparado para
continuar en:

```text
281019
```

y la secuencia de proyectos demo en:

```text
115
```

si el Odoo instalado permite ajustar sus secuencias estándar de forma segura.
