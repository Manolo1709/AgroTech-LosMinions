import serial
import time

# Conectar con Arduino
arduino = serial.Serial('COM3', 9600, timeout=2)

time.sleep(2)

print("Conectado a Arduino")

try:
    while True:
        datos = arduino.readline().decode('utf-8').strip()

        if datos:
            valores = datos.split(',')

            if len(valores) == 3:
                temperatura = float(valores[0])
                humedad = float(valores[1])
                luz = int(valores[2])

                print("Temperatura:", temperatura, "°C")
                print("Humedad:", humedad, "%")
                print("Luz:", luz)
                print("-------------------")

except KeyboardInterrupt:
    print("Programa detenido")

finally:
    arduino.close()