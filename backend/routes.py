from . import app
import os
import json
import pymongo
from flask import jsonify, request, make_response, abort, url_for  # noqa; F401
from pymongo import MongoClient
from bson import json_util
from pymongo.errors import OperationFailure
from pymongo.results import InsertOneResult
from bson.objectid import ObjectId
import sys

SITE_ROOT = os.path.realpath(os.path.dirname(__file__))
json_url = os.path.join(SITE_ROOT, "data", "songs.json")
songs_list: list = json.load(open(json_url))

# client = MongoClient(
#     f"mongodb://{app.config['MONGO_USERNAME']}:{app.config['MONGO_PASSWORD']}@localhost")
mongodb_service = os.environ.get('MONGODB_SERVICE')
mongodb_username = os.environ.get('MONGODB_USERNAME')
mongodb_password = os.environ.get('MONGODB_PASSWORD')
mongodb_port = os.environ.get('MONGODB_PORT')

print(f'The value of MONGODB_SERVICE is: {mongodb_service}')

if mongodb_service == None:
    app.logger.error('Missing MongoDB server in the MONGODB_SERVICE variable')
    # abort(500, 'Missing MongoDB server in the MONGODB_SERVICE variable')
    sys.exit(1)

if mongodb_username and mongodb_password:
    url = f"mongodb://{mongodb_username}:{mongodb_password}@{mongodb_service}"
else:
    url = f"mongodb://{mongodb_service}"


print(f"connecting to url: {url}")

try:
    client = MongoClient(url)
except OperationFailure as e:
    app.logger.error(f"Authentication error: {str(e)}")

db = client.songs
db.songs.drop()
db.songs.insert_many(songs_list)

def parse_json(data):
    return json.loads(json_util.dumps(data))

######################################################################
# INSERT CODE HERE
######################################################################
@app.route("/health", methods=["GET"])
def health():
    """Verifica el estado de salud de la aplicación y la base de datos."""
    try:
        # Intentamos hacer un ping a la base de datos para asegurar conectividad real
        client.admin.command('ping')
        return jsonify(status="OK")
    except Exception as e:
        app.logger.error(f"Health check failed: {str(e)}")
        return jsonify(status="Error", message="Database connection failed"), 503

@app.route("/count", methods=["GET"])
def count():
    """Devuelve la cantidad total de canciones en la colección."""
    try:
        count = db.songs.count_documents({})
        return jsonify(count=count), 200
    except Exception as e:
        app.logger.error(f"Error al contar documentos: {str(e)}")
        return jsonify(message="Error interno del servidor"), 500

@app.route("/song", methods=["GET"])
def get_songs():
    """Devuelve la lista completa de canciones en formato JSON."""
    try:
        songs_cursor = db.songs.find({})
        
        songs_list = list(songs_cursor)
        
        return make_response(jsonify({"songs": parse_json(songs_list)}), 200)
        
    except Exception as e:
        app.logger.error(f"Error al obtener las canciones: {str(e)}")
        return jsonify(message="Error al recuperar los datos"), 500

@app.route("/song/<int:id>", methods=["GET"])
def get_song_by_id(id):
    """Busca una canción por su campo 'id' numérico."""
    try:
        song = db.songs.find_one({"id": id})

        if not song:
            return jsonify({"message": "song with id not found"}), 404

        return make_response(jsonify(parse_json(song)), 200)

    except Exception as e:
        app.logger.error(f"Error al buscar la canción {id}: {str(e)}")
        return jsonify({"message": "Internal server error"}), 500

@app.route("/song", methods=["POST"])
def create_song():
    """Crea una nueva canción si el ID no existe previamente."""
    # Extraemos los datos del cuerpo de la petición
    new_song = request.get_json()
    song_id = new_song.get("id")

    existing_song = db.songs.find_one({"id": song_id})
    
    if existing_song:
        return jsonify({"Message": f"song with id {song_id} already present"}), 302

    try:
        insert_result = db.songs.insert_one(new_song)
        return make_response(
            jsonify({"inserted_id": parse_json(insert_result.inserted_id)}), 
            201
        )
    except Exception as e:
        app.logger.error(f"Error al insertar canción: {str(e)}")
        return jsonify({"message": "Internal server error"}), 500
    
@app.route("/song/<int:id>", methods=["PUT"])
def update_song(id):
    """Actualiza una canción existente en la base de datos."""
    # Extraemos los datos del cuerpo de la petición
    song_data = request.get_json()

    # 1. Buscar si la canción existe
    song = db.songs.find_one({"id": id})

    if song is None:
        return jsonify({"message": "song not found"}), 404

    # 2. Actualizar el documento
    # Usamos "$set" para actualizar solo los campos enviados en el JSON
    try:
        result = db.songs.update_one({"id": id}, {"$set": song_data})

        # Si el conteo de modificados es 0, significa que los datos eran idénticos
        if result.modified_count == 0:
            return jsonify({"message": "song found, but nothing updated"}), 200
        
        # Retornamos la canción actualizada (usando parse_json por el _id)
        updated_song = db.songs.find_one({"id": id})
        return make_response(jsonify(parse_json(updated_song)), 201)

    except Exception as e:
        app.logger.error(f"Error al actualizar la canción {id}: {str(e)}")
        return jsonify({"message": "Internal server error"}), 500

@app.route("/song/<int:id>", methods=["DELETE"])
def delete_song(id):
    """Elimina una canción de la base de datos basándose en su ID."""
    try:
        # Ejecutamos la eliminación en MongoDB
        result = db.songs.delete_one({"id": id})

        # Verificamos si realmente se eliminó algo
        if result.deleted_count == 0:
            return jsonify({"message": "song not found"}), 404

        # Si se eliminó (deleted_count == 1), retornamos 204 No Content
        # No se envía cuerpo en la respuesta según el estándar
        return "", 204

    except Exception as e:
        app.logger.error(f"Error al eliminar la canción {id}: {str(e)}")
        return jsonify({"message": "Internal server error"}), 500