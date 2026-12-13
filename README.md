# Monitor de mercado Chile

Aplicación interactiva para consultar el mercado chileno de tasas, monedas y materias primas, con herramientas cuantitativas. Está pensada para profesionales de tesorería, riesgo, ALM y mesas de dinero: cada número se puede recalcular con otros supuestos, comparar entre fechas y descargar.

Usa solo datos públicos y gratuitos, y la matemática del paquete `cuantbanca`, validada contra QuantLib, el Banco Central y la Reserva Federal en [finanzas-cuantitativas-banca](https://github.com/yerkocp28/finanzas-cuantitativas-banca).

![Resumen del día](docs/captura_resumen.png)

## Qué tiene

| Pestaña | Para qué sirve |
|---|---|
| **Resumen** | Último dato y cambios a 1 día, 1 semana, 1 mes, en el año y en 12 meses de 44 series. Incluye TPM, swaps cámara en pesos y UF, bonos BCP y BTU, UF, dólar, euro, cobre, petróleo, Tesoro de EE.UU. y la Encuesta de Operadores Financieros. Las tasas se muestran en puntos base y los precios en porcentaje. Tiene gráficos históricos y descarga en CSV. |
| **Curvas** | Curvas cero en pesos, UF y dólares con bootstrapping exacto, forwards instantáneas y compensación inflacionaria spot y forward. Permite comparar dos fechas, elegir entre tres interpolaciones y descargar la curva. |
| **Calculadora** | **Bono:** precio, duración, convexidad, DV01 y spread sobre swap, con la tasa de mercado de su plazo. **Swap cámara:** tasa par, valor de una posición, DV01 y sensibilidad por nodo, en pesos o UF. **Forward de dólar:** precio por paridad de tasas, puntos forward, valor y sensibilidades. |
| **Acerca de** | Fuentes, métodos, fecha de actualización y aviso. |

Cualquier fecha desde 2008 se puede reconstruir: el resumen, las curvas y la calculadora usan los datos de ese día.

![Curvas](docs/captura_curvas.png)

## Datos

| Fuente | Series | Acceso |
|---|---|---|
| Banco Central de Chile, Base de Datos Estadísticos | TPM, tasa interbancaria, swaps promedio cámara en pesos y UF, bonos en pesos y UF, UF, dólar observado, euro, cobre, petróleo WTI, Encuesta de Operadores Financieros | Token gratuito |
| FRED, Reserva Federal de St. Louis | Rendimientos del Tesoro de EE.UU. de 1 mes a 30 años | Sin clave |

Los datos se guardan en `datos/panel.csv`, un panel diario en días hábiles chilenos desde 2008. Las series que no se publican un día quedan vacías, salvo las encuestas, que siguen vigentes hasta la siguiente. La aplicación muestra el último dato disponible de cada serie y marca los que tienen más de cinco días.

## Arquitectura

```
├── app.py                  aplicación Shiny para Python: interfaz y lógica reactiva
├── monitor/
│   ├── series.py           catálogo de series: fuente, código, grupo y unidad
│   ├── actualizar.py       descarga los datos y arma el panel
│   ├── resumen.py          último dato y cambios por horizonte
│   ├── mercado.py          curvas de cada día con cuantbanca, en memoria
│   └── calculadora.py      bonos, swaps y forwards
├── datos/                  panel diario y fecha de actualización
├── tests/                  pruebas de cálculos, datos y carga de la aplicación
└── .github/workflows/      pruebas y actualización diaria de datos
```

- **La aplicación no descarga nada.** Solo lee el panel, así que carga rápido y no necesita claves.
- **Los datos se actualizan solos.** Un flujo de GitHub Actions corre cada día hábil a las 23:30 UTC, después del cierre en Chile. Descarga los últimos 45 días, arma el panel, corre las pruebas y guarda los cambios en el repositorio.
- **Los gráficos son HTML de Plotly,** con `plotly.js` cargado una sola vez desde los archivos estáticos.

## Cómo ejecutarla

Requiere Python 3.10 o superior.

```bash
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest                           # pruebas
shiny run app.py                 # abre http://127.0.0.1:8000
```

Para actualizar los datos a mano se necesita el token del Banco Central en la variable de entorno `BCCH_TOKEN` o en un archivo `.env` en la raíz, con la línea `BCCH_TOKEN=...`:

```bash
python -m monitor.actualizar              # últimos 45 días
python -m monitor.actualizar --completo   # toda la historia desde 2008
```

## Publicación

1. En el repositorio de GitHub, agrega el secreto `BCCH_TOKEN` en *Settings → Secrets and variables → Actions*. Con eso se activa la actualización diaria.
2. Publica la aplicación en un servicio con plan gratuito que acepte Shiny para Python desde GitHub, como Posit Connect Cloud, shinyapps.io o Hugging Face Spaces. Revisa los límites de cada plan. Si el servicio republica en cada cambio del repositorio, la actualización diaria también actualiza la aplicación.

## Aviso

Información con fines educativos y de análisis, con datos de cierre. No es una recomendación de inversión ni una cotización.

## Licencia

Código bajo licencia MIT. Los datos pertenecen a sus respectivas fuentes.
