# SMN Argentina para Home Assistant

Integración no oficial que trae a Home Assistant el tiempo presente, el pronóstico y las alertas del **Servicio Meteorológico Nacional (SMN)** de Argentina, para cualquier localidad del país.

> No está afiliada al SMN. Usa los mismos datos que muestra la web [smn.gob.ar](https://www.smn.gob.ar/). El SMN no publica una API documentada, así que si cambia su web la integración puede dejar de funcionar hasta que se actualice.

![Tarjetas de clima con el pronóstico del SMN para San Rafael, Mendoza](https://raw.githubusercontent.com/gabri86/ha-smn-argentina/main/docs/capturas/tarjetas.png)

## Qué incluye

**Entidad de clima** (`weather.smn_<localidad>`)
- Temperatura, humedad, presión, viento, dirección y visibilidad de la estación de referencia más cercana.
- Pronóstico diario (máxima, mínima, condición, probabilidad de lluvia).
- Pronóstico por franjas de 6 horas (madrugada, mañana, tarde y noche), que aparece como pronóstico "por hora".

**Polvo, humo y ceniza**

La tarjeta del clima de Home Assistant solo acepta una lista fija de condiciones, que no incluye polvo, humo ni ceniza. Cuando el SMN informa, por ejemplo, *"Mayormente nublado con polvo en suspensión"*, la tarjeta muestra el estado del cielo (*Nublado*) y el texto completo del SMN aparece en el sensor **Estado del tiempo**, con un ícono de polvo, humo o ceniza según corresponda, y en los detalles de la entidad de clima (`descripcion_smn`). Si el SMN informa solo polvo, la tarjeta muestra *Ventoso*; si informa solo humo o ceniza, *Niebla*.

**Sensores**
- Temperatura, sensación térmica, humedad, presión, velocidad y dirección del viento, visibilidad, estado del tiempo y hora de la observación.
- Máxima y mínima de hoy, probabilidad de lluvia de hoy.
- **Resumen de alertas**: las alertas de hoy en texto, por ejemplo *"Naranja por tormentas a la noche, amarilla a la tarde"*, o *"Sin alertas"*. Sus atributos traen el resumen de los próximos días.
- **Alerta hoy**: el nivel más alto del día (`sin_alerta`, `advertencia`, `amarilla`, `naranja`, `roja`). Los atributos traen los eventos de hoy y de los próximos días, con el nivel por franja.
- **Alerta por calor extremo** y **por frío extremo** (`sin_alerta`, `amarilla`, `naranja`, `roja`).
- **Avisos a corto plazo**: cantidad de avisos vigentes, con el detalle en los atributos.
- Un sensor por tipo de evento (lluvia, viento, tormenta, nevada, niebla, viento Zonda, polvo, humo, ceniza volcánica). El de **tormentas** viene activado; los demás vienen **deshabilitados**: activá los que te interesen.

**Frecuencia de actualización**
- Tiempo presente, alertas y avisos a corto plazo: cada **15 minutos** por defecto. Se puede cambiar entre 15 y 60 minutos desde **Ajustes → Dispositivos y servicios → SMN Argentina → Configurar**, donde también se elige el radar. El mínimo es de 15 minutos a propósito, para no cargar los servidores del SMN.
- Pronóstico y alertas por calor y frío: una vez por hora, porque el SMN los actualiza pocas veces por día.

A la noche el SMN deja de publicar la máxima y la mínima del día en curso. La integración recuerda las que publicó durante el día y las sigue mostrando hasta la medianoche (salvo que Home Assistant se haya reiniciado a la noche).

**Avisos a corto plazo**
- **Aviso a corto plazo** (`event.smn_<localidad>_aviso_corto_plazo`): registra un evento `nuevo_aviso` cada vez que el SMN emite un aviso a muy corto plazo para la localidad (tormentas fuertes, granizo o ráfagas detectadas por radar). El evento trae `titulo`, `zonas`, `emitido`, `vigente_hasta`, `instrucciones` e `imagen`. Los avisos que ya estaban vigentes cuando arranca Home Assistant no se vuelven a anunciar, para que un reinicio no repita notificaciones.

**Imágenes** (vienen deshabilitadas: activalas desde el dispositivo si las querés)
- **Radar** (`image.smn_<localidad>_radar`): la última imagen del radar del SMN más cercano a la localidad, actualizada cada 10 minutos. Si ese radar no tiene imágenes, muestra el mosaico de todo el país. Desde **Configurar** podés elegir otro radar o el mosaico.
- **Mapa de índice UV** (`image.smn_<localidad>_mapa_uv`): el mapa del pronóstico de índice UV de todo el país. El SMN no publica el índice UV como número por localidad, solo este mapa.

Mientras estén deshabilitadas no hacen ninguna consulta.

**Diagnóstico**
- **Datos actualizados** (`binary_sensor.smn_<localidad>_datos_actualizados`): `Sí` cuando la última observación tiene menos de 2 horas y el SMN responde; `No` en cualquier otro caso. Sus atributos dicen la hora y la antigüedad de la última observación, cuándo se emitió el pronóstico, cuántas consultas seguidas fallaron y el último error.

## Si el SMN no responde

La integración no cambia a otra fuente: todos los datos son siempre del SMN. Si el SMN deja de responder, conserva los últimos datos buenos y los va ocultando a medida que envejecen, para no mostrar información vieja como si fuera actual:

| Dato | Se muestra como "no disponible" cuando tiene más de |
|---|---|
| Alertas y avisos | 3 horas sin poder actualizarse |
| Tiempo presente (temperatura, humedad, viento...) | 6 horas desde la observación |
| Pronóstico | 36 horas desde que lo emitió el SMN |

Las alertas son las primeras en ocultarse a propósito: un "sin alerta" viejo puede dar una falsa tranquilidad.

Si querés un respaldo con otra fuente, podés agregar la integración Open-Meteo de Home Assistant y usar el sensor **Datos actualizados** para elegir entre una y otra en tus automatizaciones o tarjetas.

<img src="https://raw.githubusercontent.com/gabri86/ha-smn-argentina/main/docs/capturas/dispositivo.png" alt="Página del dispositivo con los sensores, el evento de avisos y el diagnóstico" width="360">

## Instalación

### Con el Marketplace (Home Assistant 2026.11 o posterior)
1. Andá a **Ajustes → Marketplace**.
2. Arriba a la derecha elegí **Add from link** (Agregar desde enlace).
3. Pegá `https://github.com/gabri86/ha-smn-argentina`. Si te pregunta el tipo, elegí **Integración**.
4. Abrí **SMN Argentina** e instalala. Si el Marketplace lo pide, reiniciá Home Assistant.

### Con HACS (Home Assistant 2026.10 o anterior)
1. En HACS, abrí el menú de los tres puntos → **Repositorios personalizados**.
2. Pegá `https://github.com/gabri86/ha-smn-argentina` y elegí la categoría **Integración**.
3. Buscá **SMN Argentina**, descargala y reiniciá Home Assistant.

### Manual
1. Copiá la carpeta `custom_components/smn_argentina` dentro de la carpeta `custom_components` de tu configuración de Home Assistant.
2. Reiniciá Home Assistant.

## Configuración

1. **Ajustes → Dispositivos y servicios → Agregar integración → SMN Argentina**.
2. Escribí el nombre de tu localidad (por ejemplo `San Rafael`), o dejá el campo vacío para usar la ubicación configurada en Home Assistant.
3. Si hay varias localidades con ese nombre, elegí la tuya de la lista.

Podés agregar la integración varias veces para seguir varias localidades.


<img src="https://raw.githubusercontent.com/gabri86/ha-smn-argentina/main/docs/capturas/agregar-localidad.png" alt="Agregar la integración escribiendo una localidad" width="380"> <img src="https://raw.githubusercontent.com/gabri86/ha-smn-argentina/main/docs/capturas/elegir-localidad.png" alt="Elegir entre varias localidades con el mismo nombre" width="380">

Para cambiar el intervalo de consulta o el radar: **Ajustes → Dispositivos y servicios → SMN Argentina → Configurar**.

<img src="https://raw.githubusercontent.com/gabri86/ha-smn-argentina/main/docs/capturas/opciones.png" alt="Opciones: intervalo de consulta y radar" width="380">

## Ejemplo de automatización

Los entity_id salen siempre en español, sin importar el idioma de tu Home Assistant. Para una localidad llamada San Rafael quedan así:

| Entidad | entity_id |
|---|---|
| Clima y pronóstico | `weather.smn_san_rafael` |
| Temperatura / sensación térmica | `sensor.smn_san_rafael_temperatura`, `sensor.smn_san_rafael_sensacion_termica` |
| Humedad / presión / visibilidad | `sensor.smn_san_rafael_humedad`, `sensor.smn_san_rafael_presion`, `sensor.smn_san_rafael_visibilidad` |
| Viento | `sensor.smn_san_rafael_velocidad_viento`, `sensor.smn_san_rafael_direccion_viento` |
| Estado del tiempo | `sensor.smn_san_rafael_estado` |
| Máxima / mínima / lluvia de hoy | `sensor.smn_san_rafael_maxima_hoy`, `sensor.smn_san_rafael_minima_hoy`, `sensor.smn_san_rafael_prob_lluvia_hoy` |
| Diagnóstico | `binary_sensor.smn_san_rafael_datos_actualizados` |
| Aviso a corto plazo (evento) | `event.smn_san_rafael_aviso_corto_plazo` |
| Imágenes (deshabilitadas) | `image.smn_san_rafael_radar`, `image.smn_san_rafael_mapa_uv` |
| Alertas | `sensor.smn_san_rafael_resumen_alertas`, `sensor.smn_san_rafael_alerta_hoy`, `sensor.smn_san_rafael_alerta_calor`, `sensor.smn_san_rafael_alerta_frio`, `sensor.smn_san_rafael_avisos_corto_plazo` |
| Alerta por evento (tormenta activada, el resto deshabilitadas) | `sensor.smn_san_rafael_alerta_tormenta`, `..._alerta_viento_zonda`, `..._alerta_lluvia`, `..._alerta_viento`, `..._alerta_nevada`, `..._alerta_niebla`, `..._alerta_polvo`, `..._alerta_humo`, `..._alerta_ceniza_volcanica` |

Si agregás dos localidades con el mismo nombre (por ejemplo San Rafael de Mendoza y de Córdoba), la segunda lleva `_2` al final.

La sensación térmica solo tiene valor cuando la estación del SMN la informa; el resto del tiempo aparece como "desconocido".

Aviso al celular cuando hay alerta por viento Zonda (primero habilitá ese sensor):

```yaml
alias: Aviso de Zonda
triggers:
  - trigger: state
    entity_id: sensor.smn_san_rafael_alerta_viento_zonda
    to: [amarilla, naranja, roja]
actions:
  - action: notify.notify
    data:
      title: "Alerta por viento Zonda"
      message: "El SMN emitió alerta {{ trigger.to_state.state }} para hoy."
```

Aviso al celular con el texto de cada aviso a corto plazo nuevo:

```yaml
alias: Aviso a corto plazo del SMN
triggers:
  - trigger: event.received
    target:
      entity_id: event.smn_san_rafael_aviso_corto_plazo
    options:
      event_type:
        - nuevo_aviso
actions:
  - action: notify.notify
    data:
      title: "{{ trigger.to_state.attributes.titulo }}"
      message: >-
        {{ trigger.to_state.attributes.instrucciones }}
        Zonas: {{ trigger.to_state.attributes.zonas | join(', ') }}.
```

## Cómo funciona

La web del SMN incluye en su página de inicio un token de acceso de corta duración (alrededor de una hora) que usa para consultar `ws1.smn.gob.ar`. La integración descarga esa página, toma el token, lo reutiliza mientras está vigente y lo renueva solo. Intenta renovarlo cuando le quedan 30 minutos: si Cloudflare frena ese pedido, sigue usando el token vigente y vuelve a probar recién a los 10 minutos, sin insistir. Hace pocos pedidos (tres cada 15 minutos y otros tres por hora, por localidad) para no cargar el servicio del SMN.

## Problemas

Para reportar un problema, lo más útil es el diagnóstico: **Ajustes → Dispositivos y servicios → SMN Argentina → ⋮ → Descargar diagnóstico**. Trae la configuración, el estado de las consultas y las últimas respuestas del SMN, sin el token de acceso. Adjuntalo al issue.

Si la integración no carga, activá el registro de depuración y abrí un issue con el log:

```yaml
logger:
  logs:
    custom_components.smn_argentina: debug
```

## Licencia

MIT. Datos: © Servicio Meteorológico Nacional.
