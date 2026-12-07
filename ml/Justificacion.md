# AgroTech — Reconstrucción del sistema de Machine Learning e integración IoT

## 1. Introducción

AgroTech es un proyecto orientado a la monitorización y gestión inteligente de parcelas agrícolas mediante la recopilación de datos ambientales, el procesamiento de información agronómica y la aplicación de técnicas de Machine Learning.

Durante el desarrollo del proyecto hemos llegado a un punto en el que consideramos necesario replantear la arquitectura del módulo de Machine Learning. El objetivo no es simplemente añadir nuevas funcionalidades o corregir errores puntuales, sino construir una base sólida, organizada y comprensible que permita desarrollar modelos fiables y que puedan evolucionar conforme dispongamos de nuevos datos.

Esta decisión también coincide con una mejora importante del proyecto: la incorporación de hardware real mediante Arduino y sensores físicos. Esto nos permitirá dejar de depender exclusivamente de datos simulados y comenzar a recopilar mediciones del entorno de una planta real.

Por tanto, esta nueva etapa se centra en dos objetivos principales:

- Reconstruir el sistema de Machine Learning desde cero, estableciendo una arquitectura clara y un flujo de datos bien definido.
- Incorporar sensores físicos para obtener datos ambientales reales que puedan utilizarse en el procesamiento agronómico y en el entrenamiento y evaluación de futuros modelos.

---

## 2. ¿Por qué hemos decidido empezar de cero?

Durante las primeras fases de desarrollo se implementó un sistema de Machine Learning que incluía diferentes tipos de predicción y clasificación.

Sin embargo, a medida que el proyecto fue creciendo, el código del módulo comenzó a acumular complejidad. Se incorporaron nuevas funcionalidades, modificaciones y características relacionadas con las parcelas, pero no se mantuvo una separación suficientemente clara entre las distintas responsabilidades del sistema.

Esto provocó que el funcionamiento general del modelo resultara difícil de seguir, mantener y ampliar.

En lugar de continuar añadiendo cambios sobre una implementación cuya estructura no estaba suficientemente clara, hemos decidido eliminar el código anterior del módulo de Machine Learning y reconstruirlo progresivamente.

### 2.1. Problemas detectados en el planteamiento anterior

**1. Complejidad y organización del código**

El código había crecido considerablemente y resultaba complicado identificar qué responsabilidad tenía cada parte.

No existía una separación suficientemente clara entre la preparación de los datos, el procesamiento de variables, el entrenamiento, la evaluación y la generación de predicciones.

Esto dificultaba comprender el funcionamiento interno del sistema y localizar posibles errores.

**2. Dificultad para comprender el flujo completo de los datos**

Para desarrollar un modelo correctamente necesitamos conocer el recorrido que realizan los datos desde su origen hasta que se genera una predicción.

Era necesario tener claramente identificados aspectos como:

- De dónde proceden los datos.
- Cómo se almacenan y recuperan.
- Qué transformaciones se aplican.
- Qué variables utiliza cada modelo.
- Cómo se construyen los conjuntos de entrenamiento y validación.
- Cómo se generan y almacenan las predicciones.

La falta de una estructura suficientemente definida hacía más difícil garantizar la trazabilidad de este proceso.

**3. Evolución del modelo de parcelas**

El proyecto ha ido incorporando nuevas características a las parcelas, como el tipo de cultivo, las propiedades del suelo y otros parámetros agronómicos.

Estas características deben integrarse correctamente en el sistema de Machine Learning. No basta con añadirlas directamente a las entradas de un modelo: es necesario estudiar su significado, su formato, su disponibilidad y su utilidad real para cada predicción.

Por ello, consideramos necesario revisar desde el principio cómo se representan las parcelas y cómo se relacionan sus características con las mediciones ambientales.

**4. Necesidad de separar responsabilidades**

El nuevo sistema debe diferenciar claramente:

- Recopilación de datos.
- Validación y limpieza.
- Procesamiento y cálculo de variables agronómicas.
- Construcción de datasets.
- Entrenamiento de modelos.
- Evaluación de resultados.
- Generación de predicciones.
- Integración con el backend y el frontend.

Esta separación permitirá modificar una parte del sistema sin tener que alterar innecesariamente las demás.

**5. Necesidad de mejorar la calidad y trazabilidad de los datos**

Un modelo de Machine Learning depende directamente de la calidad de los datos utilizados para entrenarlo.

Necesitamos conocer qué información estamos utilizando, de dónde procede, qué unidades tiene y qué transformaciones ha recibido.

También debemos distinguir entre datos simulados y mediciones reales, evitando tratarlos como si tuvieran exactamente el mismo origen y fiabilidad.

### 2.2. ¿Por qué no hemos mantenido el modelo anterior y lo hemos ido modificando?

Mantener el modelo anterior habría supuesto continuar trabajando sobre una estructura que ya presentaba dificultades de comprensión y mantenimiento.

Aunque algunas partes pudieran ser aprovechables, consideramos que seguir incorporando funcionalidades sobre esa base podía aumentar todavía más la complejidad.

La reconstrucción nos permite:

- Diseñar una arquitectura antes de implementar funcionalidades.
- Entender cada operación matemática y cada transformación.
- Elegir conscientemente las variables de entrada y los objetivos de predicción.
- Evitar dependencias innecesarias entre componentes.
- Comparar diferentes algoritmos de manera ordenada.
- Evaluar los modelos con métricas adecuadas.
- Facilitar futuras ampliaciones y mantenimiento.

**Empezar de cero no significa descartar todo el trabajo realizado en AgroTech.** Significa aprovechar los conocimientos adquiridos durante las primeras fases para construir una implementación mejor estructurada y adaptada a las necesidades actuales del proyecto.

---

## 3. Incorporación de Arduino y sensores físicos

Una de las mejoras más importantes de esta nueva etapa es la incorporación de hardware para recopilar información directamente del entorno.

Hasta ahora, buena parte de las pruebas de monitorización se realizaban utilizando datos simulados. Estos datos permiten desarrollar funcionalidades y comprobar el comportamiento de la aplicación, pero no representan necesariamente las variaciones que se producen en una planta real.

Para avanzar hacia un sistema más cercano a una aplicación agrícola real, hemos decidido utilizar Arduino y diferentes sensores electrónicos.

El prototipo físico se instalará inicialmente en una maceta, donde podremos realizar mediciones controladas y estudiar cómo evolucionan las condiciones ambientales.

### 3.1. Variables que vamos a medir

En esta primera versión nos centraremos en tres variables principales:

| Variable | Sensor | Unidad |
|---|---|---|
| Temperatura ambiental | DHT11/DHT22, según el módulo disponible | °C |
| Humedad ambiental | DHT11/DHT22, según el módulo disponible | % |
| Luminosidad | Fotoresistencia LDR | Valor relativo o lectura calibrada |

Estas variables permitirán disponer de información ambiental obtenida directamente mediante sensores físicos.

La temperatura y la humedad ambiental ayudarán a caracterizar las condiciones en las que se encuentra la planta. La luminosidad permitirá observar los cambios de luz que recibe durante el día.

En una fase posterior podremos ampliar el prototipo incorporando un sensor capacitivo de humedad del suelo, que será especialmente importante para estudiar el estado hídrico de la planta.

### 3.2. ¿Qué aporta trabajar con sensores reales?

La incorporación de sensores supone una mejora importante respecto al uso exclusivo de datos simulados.

**Mediciones del entorno real**

Los valores procederán de condiciones físicas observables, no de números generados artificialmente.

**Variabilidad natural**

Podremos observar cómo cambian la temperatura, la humedad ambiental y la luminosidad a lo largo del día, así como las diferencias entre distintas condiciones.

**Construcción de un histórico propio**

Cada medición podrá almacenarse con su fecha, hora, dispositivo de origen y parcela asociada. Esto permitirá construir progresivamente un conjunto de datos propio de AgroTech.

**Posibilidad de validar los modelos**

Cuando dispongamos de suficientes mediciones, podremos comparar las predicciones del modelo con los valores que realmente registran los sensores.

**Mayor realismo en la demostración**

El proyecto dejará de ser únicamente una aplicación que procesa datos de ejemplo y pasará a disponer de un sistema físico capaz de recopilar información del entorno.

### 3.3. Arquitectura de comunicación

El flujo previsto para la adquisición de datos será el siguiente:

```text
        SENSORES FÍSICOS
   ┌─────────────────────────┐
   │ Temperatura ambiental   │
   │ Humedad ambiental       │
   │ Luminosidad             │
   └────────────┬────────────┘
                │
                ▼
          ARDUINO / PLACA
   ┌─────────────────────────┐
   │ Lectura de sensores     │
   │ Conversión de valores   │
   │ Preparación de datos    │
   └────────────┬────────────┘
                │
                ▼
          COMUNICACIÓN
   ┌─────────────────────────┐
   │ Envío mediante WiFi     │
   │ o conexión con pasarela │
   └────────────┬────────────┘
                │
                ▼
            FASTAPI
   ┌─────────────────────────┐
   │ Recepción de mediciones │
   │ Validación              │
   │ Identificación del      │
   │ dispositivo y parcela   │
   └────────────┬────────────┘
                │
                ▼
          BASE DE DATOS
   ┌─────────────────────────┐
   │ Histórico de sensores   │
   │ Fecha y hora            │
   │ Procedencia del dato    │
   └────────────┬────────────┘
                │
                ▼
             AGROTECH
   ┌─────────────────────────┐
   │ Procesamiento           │
   │ Cálculos agronómicos    │
   │ Machine Learning        │
   │ Visualización           │
   └─────────────────────────┘
```

La frecuencia objetivo de adquisición será de 15 minutos, siempre que el hardware y la comunicación lo permitan.

Cada medición deberá conservar su marca temporal y su procedencia. No se deben generar datos ficticios para completar intervalos en los que no haya habido lecturas.

**Importante:** la placa concreta determinará cómo se realiza la comunicación. Si utilizamos un Arduino UNO convencional sin conectividad WiFi, necesitaremos una conexión o dispositivo adicional. Si utilizamos un ESP32, podremos realizar la comunicación inalámbrica directamente.

---

## 4. Nuevo enfoque del sistema de Machine Learning

La reconstrucción del módulo de ML no consiste únicamente en seleccionar un algoritmo nuevo.

Primero necesitamos establecer qué queremos predecir, qué información necesitamos y cómo vamos a comprobar que los resultados son correctos.

El nuevo sistema se desarrollará de manera progresiva.

### 4.1. Predicción de humedad del suelo

Uno de los objetivos principales será desarrollar un modelo capaz de estimar la evolución futura de la humedad del suelo.

Para ello tendremos que disponer de mediciones de humedad del suelo, además de variables ambientales y características de la parcela.

Algunas variables que podrán estudiarse son:

- Humedad actual del suelo.
- Temperatura ambiental.
- Humedad ambiental.
- Luminosidad.
- Hora y fecha de la medición.
- Tipo de cultivo.
- Tipo de suelo.
- Parámetros agronómicos de la parcela.
- Mediciones anteriores.

El objetivo será estimar la humedad del suelo en horizontes temporales definidos, por ejemplo, a corto plazo.

Para evaluar el modelo utilizaremos métricas como:

- MAE: error absoluto medio.
- RMSE: raíz del error cuadrático medio.
- R²: coeficiente de determinación.

### 4.2. Clasificación del estado hídrico

También se estudiará la posibilidad de clasificar el estado hídrico de la parcela en diferentes categorías:

- ÓPTIMO.
- VIGILAR.
- RIEGO_URGENTE.
- ENCHARCADO.

Inicialmente se establecerán criterios agronómicos documentados para determinar estas situaciones.

No tendría sentido entrenar un clasificador para reproducir unas reglas que ya podemos aplicar directamente. Primero debemos definir correctamente los criterios y, si posteriormente conseguimos etiquetas fiables, podremos estudiar un modelo de clasificación supervisado.

### 4.3. Detección de anomalías

Otro objetivo será detectar posibles problemas en las mediciones de los sensores.

Por ejemplo:

- Valores fuera de los rangos físicos esperados.
- Cambios bruscos e injustificados.
- Sensores que mantienen exactamente el mismo valor durante demasiado tiempo.
- Ausencia de mediciones.
- Lecturas incoherentes entre variables.

Esta funcionalidad permitirá diferenciar entre una medición anómala, un problema de calidad de datos y un posible fallo del sensor.

---

## 5. Dificultades y limitaciones que debemos tener en cuenta

La nueva implementación también presenta dificultades que debemos abordar desde el principio.

### 5.1. Cantidad de datos disponibles

Un problema importante es que un modelo de Machine Learning necesita una cantidad suficiente de datos para aprender patrones.

Al empezar a utilizar sensores físicos no tendremos inmediatamente un conjunto de datos suficientemente grande.

Necesitaremos recopilar mediciones durante diferentes días y condiciones ambientales.

Por tanto, las primeras lecturas servirán principalmente para comprobar el funcionamiento del sistema y construir nuestro histórico.

No debemos presentar un modelo entrenado con unas pocas mediciones como un modelo fiable o validado.

### 5.2. Calibración de los sensores

Los sensores electrónicos no siempre proporcionan directamente una medición agronómica precisa.

Por ejemplo, una fotoresistencia proporciona una lectura relacionada con la luz recibida, pero no equivale directamente a radiación solar expresada en unidades agronómicas.

Del mismo modo, un sensor capacitivo de humedad del suelo necesita calibración para interpretar correctamente sus valores en un determinado sustrato.

Por ello será necesario documentar las unidades, los rangos y las limitaciones de cada sensor.

### 5.3. Diferencias entre datos simulados y reales

Los datos simulados pueden ser útiles durante el desarrollo, pero no deben mezclarse indiscriminadamente con las mediciones reales.

Un modelo podría aprender patrones artificiales que no se corresponden con el comportamiento de una planta.

Para evitarlo, cada medición tendrá que identificar su origen:

- `real`: procedente de sensores físicos.
- `simulated`: generada por el simulador.

También será necesario estudiar cómo utilizar ambos conjuntos de datos sin introducir sesgos en el entrenamiento y la evaluación.

### 5.4. Variabilidad de las condiciones ambientales

Una maceta proporciona un entorno controlado para comenzar, pero no representa toda la complejidad de una parcela agrícola.

Las condiciones pueden cambiar considerablemente dependiendo de la ubicación, el tipo de suelo, el cultivo, la exposición solar y otros factores.

Por tanto, los resultados obtenidos inicialmente tendrán un alcance limitado al entorno experimental utilizado.

### 5.5. Ausencia de histórico suficiente de humedad del suelo

En la primera versión vamos a recopilar temperatura ambiental, humedad ambiental y luminosidad.

Estas variables aportan información útil, pero no permiten conocer directamente cuánta agua contiene la tierra.

Para entrenar y validar correctamente un modelo que prediga la humedad del suelo necesitaremos incorporar un sensor específico de humedad del suelo y recopilar suficientes mediciones.

Esta es una de las principales ampliaciones previstas del prototipo físico.

---

## 6. Nueva metodología de desarrollo

Para evitar repetir los problemas anteriores, seguiremos una metodología por fases.

| Fase | Trabajo | Resultado esperado |
|---|---|---|
| 1 | Auditoría del proyecto actual | Conocer la estructura y los datos disponibles |
| 2 | Diseño del modelo de datos | Definir cómo se almacenan parcelas y mediciones |
| 3 | Integración de sensores | Obtener mediciones físicas |
| 4 | Integración con FastAPI | Recibir y almacenar datos reales |
| 5 | Procesamiento agronómico | Preparar variables y cálculos |
| 6 | Construcción de datasets | Preparar datos para entrenamiento |
| 7 | Desarrollo de modelos | Entrenar modelos sencillos y compararlos |
| 8 | Evaluación | Medir el rendimiento y detectar limitaciones |
| 9 | Integración final | Incorporar las predicciones a AgroTech |

No se desarrollarán modelos complejos sin disponer previamente de un conjunto de datos correctamente estructurado.


---

## 7. Objetivos de esta nueva etapa

Con esta reconstrucción pretendemos conseguir:

1. Una arquitectura de Machine Learning organizada y mantenible.
2. Un flujo de datos comprensible desde la adquisición hasta la predicción.
3. Una integración funcional con sensores físicos.
4. Un histórico de mediciones ambientales reales.
5. Una separación clara entre datos reales y simulados.
6. Una base de datos preparada para construir datasets de entrenamiento.
7. Modelos evaluados mediante métricas objetivas.
8. Una integración progresiva con la aplicación AgroTech.

## 8. Conclusión

La decisión de eliminar el anterior módulo de Machine Learning y comenzar su desarrollo desde cero responde a la necesidad de mejorar la calidad técnica, la organización y la comprensión del sistema.

Continuar ampliando una implementación que había adquirido demasiada complejidad habría dificultado el mantenimiento y la evolución del proyecto.

La reconstrucción nos permitirá diseñar una arquitectura adecuada a las características actuales de las parcelas y a los nuevos objetivos de AgroTech.

Además, la incorporación de Arduino y sensores físicos supone un paso importante: empezaremos a recopilar información real sobre el entorno de una planta, construyendo progresivamente nuestro propio histórico de datos.

De esta manera, AgroTech evolucionará desde un sistema que utiliza principalmente datos de prueba hacia una plataforma capaz de adquirir información del mundo real, procesarla y utilizarla para desarrollar modelos predictivos.

**La prioridad ya no es tener muchos modelos implementados, sino disponer de datos fiables, comprender cómo funcionan los algoritmos y conseguir que cada predicción tenga una justificación técnica y pueda evaluarse frente a mediciones reales.**