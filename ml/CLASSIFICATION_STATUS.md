# Estado del paso de clasificación

No se ha entrenado un clasificador deliberadamente.

Para entrenarlo hace falta acordar umbrales de humedad por cultivo y tipo de suelo
con una fuente agronómica o calibración del sensor. No se deben reutilizar umbrales
de alertas/riego de la aplicación porque el clasificador pedido es una funcionalidad
distinta y el usuario indicó dejar fuera la lógica de riego.

En la instantánea actual el objetivo es sintético y toma valores de 49,69 % a
56,88 %. Sin un criterio calibrado, asignar categorías (bajo/adecuado/alto) sería una
decisión arbitraria; entrenar y mostrar precision, recall, F1 o matriz de confusión
podría aparentar una validación inexistente. Por tanto no se publica un artefacto de
clasificación ni métricas ficticias.

Para completar este paso: definir los límites por combinación de cultivo/suelo,
aplicarlos al objetivo con etiquetas claramente marcadas como simuladas, comprobar
que hay ejemplos suficientes de cada clase en train y test, y solo entonces entrenar
y evaluar un clasificador. Aun así, los resultados solo describirían la regla
sintética hasta contar con mediciones reales de humedad del suelo.
