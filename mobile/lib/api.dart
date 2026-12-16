import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

/// From the Android emulator the host machine is 10.0.2.2. On a real phone, use your laptop's LAN IP:
///   flutter run --dart-define=API_URL=http://192.168.1.20:8000
const String apiUrl = String.fromEnvironment('API_URL', defaultValue: 'http://10.0.2.2:8000');

class ApiException implements Exception {
  final int status;
  final String message;
  ApiException(this.status, this.message);
  @override
  String toString() => message;
}

class Api {
  Api._();
  static final Api instance = Api._();

  String? _token;
  Map<String, dynamic>? user;

  Future<bool> restore() async {
    final prefs = await SharedPreferences.getInstance();
    _token = prefs.getString('token');
    if (_token == null) return false;
    try {
      user = await _get('/auth/me') as Map<String, dynamic>;
      return true;
    } catch (_) {
      await logout();
      return false;
    }
  }

  Future<void> login(String email, String password) async {
    final res = await http.post(Uri.parse('$apiUrl/auth/login'),
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body: {'username': email, 'password': password});
    final body = _decode(res);
    _token = body['access_token'];
    user = body['user'];
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('token', _token!);
  }

  Future<void> logout() async {
    _token = null;
    user = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('token');
  }

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (_token != null) 'Authorization': 'Bearer $_token',
      };

  dynamic _decode(http.Response res) {
    final text = utf8.decode(res.bodyBytes);
    if (res.statusCode >= 400) {
      String msg = res.reasonPhrase ?? 'Error';
      try {
        final d = jsonDecode(text)['detail'];
        msg = d is String ? d : jsonEncode(d);
      } catch (_) {}
      throw ApiException(res.statusCode, msg);
    }
    return text.isEmpty ? null : jsonDecode(text);
  }

  Future<dynamic> _get(String path) async =>
      _decode(await http.get(Uri.parse('$apiUrl$path'), headers: _headers).timeout(const Duration(seconds: 30)));

  Future<dynamic> _post(String path, [Object? body]) async => _decode(await http
      .post(Uri.parse('$apiUrl$path'), headers: _headers, body: body == null ? null : jsonEncode(body))
      .timeout(const Duration(seconds: 60)));

  Future<List<dynamic>> machines() async => await _get('/machines') as List<dynamic>;
  Future<Map<String, dynamic>> chat(String q, int? machineId) async =>
      await _post('/chat', {'question': q, 'machine_id': machineId}) as Map<String, dynamic>;
  Future<Map<String, dynamic>> createIncident(int machineId, String description, String faultCode) async =>
      await _post('/incidents', {
        'machine_id': machineId,
        'description': description,
        if (faultCode.isNotEmpty) 'fault_code': faultCode,
      }) as Map<String, dynamic>;
  Future<Map<String, dynamic>> draft(int incidentId) async =>
      await _post('/work-orders/draft', {'incident_id': incidentId}) as Map<String, dynamic>;
  Future<List<dynamic>> workOrders([String? status]) async =>
      await _get('/work-orders${status == null ? '' : '?status=$status'}') as List<dynamic>;
  Future<Map<String, dynamic>> setStatus(int id, String status, [String? resolution]) async =>
      await _post('/work-orders/$id/status', {'status': status, 'resolution': resolution}) as Map<String, dynamic>;
}
