# Monitor de mercado Chile

Aplicación interactiva para consultar el mercado chileno de tasas, monedas, inflación y política monetaria, con herramientas cuantitativas. Está pensada para profesionales de tesorería, riesgo, ALM y mesas de dinero, y también para quien está aprendiendo. Cada número se puede recalcular para otra fecha, compararse en el tiempo y descargarse, y cada concepto tiene su explicación a un clic.

Usa solo datos públicos y gratuitos, y la matemática del paquete `cuantbanca`, validada contra QuantLib, el Banco Central y la Reserva Federal en [finanzas-cuantitativas-banca](https://github.com/yerkocp28/finanzas-cuantitativas-banca).

**[Abrir el monitor en Posit Connect Cloud](https://01a27a15-9675-cef9-40b3-1fef41967209.share.connect.posit.cloud/)**. Si estuvo inactivo, tarda unos segundos en despertar.

![Resumen del día](docs/captura_resumen.png)

## Qué tiene

| Sección | Para qué sirve |
|---|---|
| **Resumen** | Cinta con los indicadores clave, tarjetas con tendencia de tres meses, una **lectura del día** escrita automáticamente y las diez tasas que más se movieron. Incluye historia de tasas y precios con selector de rango y navegador, y una tabla de 44 series con cambios a 1 día, 1 semana, 1 mes, en el año y en 12 meses. |
| **Curvas** | Curvas cero en pesos, UF y dólares con bootstrapping exacto, comparadas con otra fecha. Muestra el cambio de cada nodo en puntos base, las forwards instantáneas, la historia de la pendiente de 10 años menos 2 años y una lectura de la forma de la curva. |
| **Política monetaria** | Qué TPM descuenta el mercado: la trayectoria implícita en los swaps cámara, hoy y hace un mes, frente a la TPM vigente y a la Encuesta de Operadores Financieros, con el número de alzas o recortes de 25 pb que equivale. |
| **Inflación y UF** | Compensación inflacionaria por plazo, promedio y de cada año, frente a la meta de 3% y su rango de tolerancia. Incluye la UF proyectada por los swaps a 24 meses y la historia de la compensación a 2, 5 y 10 años. |
| **Calculadora** | **Bono:** precio, duración, convexidad, DV01 y spread sobre swap, con un escenario de tasas que compara el precio exacto con las aproximaciones. **Swap cámara:** tasa par, valor, DV01 y sensibilidad por nodo. **Forward de dólar:** precio por paridad de tasas, puntos forward y sensibilidades. Cada resultado se explica en palabras. |
| **Guía** | Cómo usar el monitor, un glosario con buscador de 29 términos, fuentes, métodos, aviso y licencias. |

Una sola fecha, en la barra superior, controla toda la aplicación: cualquier día desde 2008 se puede reconstruir.

![Trayectoria implícita de la TPM](docs/captura_politica.png)

Más capturas: [Curvas](docs/captura_curvas.png) · [Inflación y UF](docs/captura_inflacion.png) · [Calculadora](docs/captura_calculadora.png).

## Diseño

- **Gráficos de [Highcharts](https://www.highcharts.com):** tooltip compartido con cruz, selector de rango (1M a Todo), navegador, zoom por arrastre, pantalla completa y menú para ver la tabla de datos o descargar CSV, Excel, PNG o SVG.
- **Estilo sobrio, tipo Apple, con modo oscuro tipo terminal.** Tipografía del sistema o Inter, cifras tabulares en las tablas, tarjetas con bordes finos y un interruptor de modo claro u oscuro en la barra.
- **Color con significado.** La paleta categórica y el par divergente están validados para daltonismo. Azul significa que sube y rojo que baja, siempre con flecha y signo, así el color nunca va solo. Cada serie conserva su color aunque se quiten otras del gráfico.
- **Didáctico.** Cada título tiene un ícono de ayuda con la definición del glosario, y las secciones de análisis traen una lectura automática de los datos del día con la fórmula que los respalda.

![Modo oscuro](docs/captura_resumen_oscuro.png)

## Datos

| Fuente | Series | Acceso |
|---|---|---|
| Banco Central de Chile, Base de Datos Estadísticos | TPM, tasa interbancaria, swaps promedio cámara en pesos y UF, bonos en pesos y UF, UF, dólar observado, euro, cobre, petróleo WTI, Encuesta de Operadores Financieros | Token gratuito |
| FRED, Reserva Federal de St. Louis | Rendimientos del Tesoro de EE.UU. de 1 mes a 30 años | Sin clave |

Los datos se guardan en `datos/panel.csv`, un panel diario en días hábiles chilenos desde 2008. Las series que no se publican un día quedan vacías, salvo las encuestas, que siguen vigentes hasta la siguiente. La aplicación muestra el último dato disponible de cada serie y marca los que tienen más de cinco días.

## Métodos

- **Curvas cero:** bootstrapping exacto con las convenciones del swap cámara (un pago hasta 18 meses, semestral después, act/360 y días hábiles de Chile), con tres interpolaciones.
- **TPM implícita:** tasa forward a un mes de la curva swap en pesos, en base act/360, comparable con la TPM. Incluye premio por plazo.
- **Compensación inflacionaria:** `(1 + tasa en pesos) / (1 + tasa en UF) − 1`, con curvas cero para el día y con tasas par para la historia.
- **UF proyectada:** `UF hoy × DF_UF(t) / DF_CLP(t)`.
- **Forward de dólar:** paridad cubierta con la curva swap en pesos y la del Tesoro de EE.UU., sin base entre monedas.

## Arquitectura

```
├── app.py                  interfaz y lógica reactiva (Shiny para Python)
├── monitor/
│   ├── series.py           catálogo de series: fuente, código, grupo y unidad
│   ├── actualizar.py       descarga los datos y arma el panel
│   ├── resumen.py          último dato y cambios por horizonte
│   ├── mercado.py          curvas de cada día con cuantbanca, en memoria
│   ├── analisis.py         TPM implícita, UF proyectada, compensación y pendiente
│   ├── calculadora.py      bonos, swaps y forwards
│   ├── graficos.py         opciones de Highcharts armadas en Python
│   ├── textos.py           glosario y lecturas automáticas
│   ├── vistas.py           cinta, tablas y mini gráficos en HTML
│   └── formato.py          números y fechas en español de Chile
├── www/
│   ├── monitor.css         estilo: tokens de color por rol, modo claro y oscuro
│   └── monitor.js          tema de Highcharts, colores por rol y buscador del glosario
├── datos/                  panel diario y fecha de actualización
├── tests/                  pruebas de cálculos, textos, gráficos y carga de la aplicación
└── .github/workflows/      pruebas y actualización diaria de datos
```

- **La aplicación no descarga datos.** Solo lee el panel, así que carga rápido y no necesita claves.
- **Los gráficos se arman en Python y se dibujan en el navegador.** Los colores viajan como roles, por ejemplo `"@s1"` o `"@sube"`, y `monitor.js` los cambia por el color del tema activo. Así, al pasar a modo oscuro los gráficos se redibujan sin volver al servidor.
- **Los datos se actualizan solos.** Un flujo de GitHub Actions corre cada día hábil a las 23:30 UTC, después del cierre en Chile. Descarga los últimos 45 días, arma el panel, corre las pruebas y guarda los cambios en el repositorio.

## Cómo ejecutarla

Requiere Python 3.10 o superior, y conexión a internet para cargar Highcharts y la tipografía.

```bash
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest                           # pruebas
shiny run app.py                 # abre http://127.0.0.1:8000
```

Para actualizar los datos a mano se necesita el token del Banco Central en la variable de entorno `BCCH_TOKEN` o en un archivo `.env` en la raíz, con la línea `BCCH_TOKEN=...`. El Tesoro de EE.UU. viene de FRED, que pide la clave gratuita `FRED_API_KEY` (se solicita en fredaccount.stlouisfed.org); sin ella, esas tasas conservan sus datos anteriores:

```bash
python -m monitor.actualizar              # últimos 45 días
python -m monitor.actualizar --completo   # toda la historia desde 2008
```

## Publicación

1. En el repositorio de GitHub, agrega los secretos `BCCH_TOKEN` y `FRED_API_KEY` en *Settings → Secrets and variables → Actions*. Con eso se activa la actualización diaria.
2. El monitor está publicado en [Posit Connect Cloud](https://01a27a15-9675-cef9-40b3-1fef41967209.share.connect.posit.cloud/). Para publicar una copia propia, usa un servicio con plan gratuito que acepte Shiny para Python desde GitHub, como Posit Connect Cloud, shinyapps.io o Hugging Face Spaces. Revisa los límites de cada plan. Si el servicio republica en cada cambio del repositorio, la actualización diaria también actualiza la aplicación.

## Aviso

Información con fines educativos y de análisis, con datos de cierre. No es una recomendación de inversión ni una cotización. Los precios forward y la TPM implícita son referencias teóricas.

## Licencias

El código está bajo licencia MIT. Los datos pertenecen a sus fuentes. Highcharts es gratuito para uso personal, educativo y sin fines de lucro; un uso comercial requiere una licencia de Highsoft.
