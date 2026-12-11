# Datos demo CPE-FO02

## Fuente

Datos tomados de la evidencia visual del formato CPE-FO02 suministrada el
25/08/2026.

## Encabezado del ejemplo

```text
Requerimiento: BIENES
Fecha de solicitud: 24-jul-2026
Vicerrectoría: Ejecutiva
Sede / CUNAD / CeCo: Bogotá
Validación técnica disponible:
- Mercadeo
- Tecnología
- Infraestructura
```

Para la base local NO se pretende declarar que `Vicerrectoría Ejecutiva` sea
parte del organigrama oficial vigente. Es un valor de referencia del documento.

## Código presupuestal observado

```text
CSCM-112-5195-2026-281016
```

## Productos / servicios observados

```text
1. CABEZAS BEAM (montaje viernes 7:00a.m. se entrega el sabado 9:00a.m.)
   UND | 6 | 1.800.000

2. TORO MECANICO
   UND | 1 | 4.118.800

3. DEMOLEDOR
   UND | 1 | 3.618.800

4. CANCHA DE TEJO
   UND | 3 | 5.118.800

5. JENGA GIGANTE
   UND | 3 | 1.518.800

6. MARTILLO DE FUERZA
   UND | 1 | 3.618.800

7. CERVEZA EN LATA Y LECHONA
   UND | 1500 | 6.000.000

8. MEC desde 6:00 p.m. a 1:00 a.m.
   UND | 1 | 1.800.000

9. LIBRAS DE CAFE (despacho sábado 25 de julio)
   LBS | 25

10. GALLETITAS
    CAJAS | 20

11. VASOS Y MEZCLADORES
    PAQ x 50und | 30

12. AROMATICAS
    CAJAS | 20

13. ANIMADOR
    UND | 1 | 550.000

14. LOGISTICOS
    UND | 6 | 1.500.000

15. PLANTA ELECTRICA
    UND | 1 | 6.500.000

16. BANDERINES
    MTS | 700 | 500.000

17. PREMIOS (celulares)
    UND | 5 | 4.000.000

18. PREMIOS (Scooters)
    UND | 3 | 4.500.000

19. PREMIOS (TV)
    UND | 3 | 5.400.000

20. PREMIOS (Bonos)
    UND | 25 | 1.250.000

21. BINGO VIRTUAL 8:00 p.m. streaming
    UND | 1 | 4.750.000

23. REFRIGERIOS / MEDELLIN - Cra. 67A #48D - 98
    UND | 40 | 480.000

24. REFRIGERIOS / BARRANQUILLA - Cl. 75 #45 - 06
    UND | 24 | 288.000

25. REFRIGERIOS / MONTERIA - Cra. 4 # 30 - 20
    UND | 46 | 552.000

26. REFRIGERIOS / Neiva - Cll. 44 # 1 - 109
    UND | 52 | 624.000

27. REFRIGERIOS / SANTA MARTA - Av libertador 29 - 13
    UND | 60 | 720.000

28. REFRIGERIOS / SINCELEJO - Cra. 20 # 24 - 51
    UND | 53 | 636.000

29. REFRIGERIOS / Ibagué - Cra. 5 # 11 - 65
    UND | 95 | 1.140.000

30. Acarreo Mobiliario
    UND | 1 | 400.000
```

El documento muestra un total:

```text
64.384.000
```

Algunas celdas de presupuesto están combinadas entre varias líneas en la
evidencia. No se debe inventar una distribución individual no visible.

## Observación del solicitante

```text
Es importante que el despacho de los refrigerios en las diferentes regionales
se haga a las 1:30 p.m.
```

## Datos demo a preparar por ORM local

```text
Proveedor:
Proveedor Eventos CPE-FO02 Demo

Centro de costo analítico:
Bogotá - CPE-FO02 Demo

Productos/servicios:
crear los ítems anteriores como product.product/product.template estándar.

Proveedor de producto:
relacionar el proveedor demo mediante product.supplierinfo cuando corresponda.
```

No cargar estos datos desde `__manifest__.py`.
