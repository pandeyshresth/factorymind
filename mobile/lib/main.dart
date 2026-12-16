import 'package:flutter/material.dart';

import 'api.dart';
import 'screens/ask_screen.dart';
import 'screens/login_screen.dart';
import 'screens/report_screen.dart';
import 'screens/work_orders_screen.dart';

void main() => runApp(const FactoryMindApp());

const amber = Color(0xFFE8A317);
const ink = Color(0xFF17201D);

class FactoryMindApp extends StatelessWidget {
  const FactoryMindApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'FactoryMind',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: amber, primary: ink, secondary: amber),
        useMaterial3: true,
        inputDecorationTheme: const InputDecorationTheme(border: OutlineInputBorder()),
      ),
      home: const _Boot(),
    );
  }
}

class _Boot extends StatefulWidget {
  const _Boot();
  @override
  State<_Boot> createState() => _BootState();
}

class _BootState extends State<_Boot> {
  bool? _loggedIn;

  @override
  void initState() {
    super.initState();
    Api.instance.restore().then((ok) => setState(() => _loggedIn = ok));
  }

  @override
  Widget build(BuildContext context) {
    if (_loggedIn == null) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    return _loggedIn!
        ? HomeShell(onLogout: () => setState(() => _loggedIn = false))
        : LoginScreen(onLoggedIn: () => setState(() => _loggedIn = true));
  }
}

class HomeShell extends StatefulWidget {
  final VoidCallback onLogout;
  const HomeShell({super.key, required this.onLogout});
  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    final pages = [const AskScreen(), ReportScreen(onDrafted: () => setState(() => _tab = 2)), const WorkOrdersScreen()];
    return Scaffold(
      appBar: AppBar(
        backgroundColor: ink,
        foregroundColor: Colors.white,
        title: const Text('◆ FactoryMind'),
        actions: [
          Center(child: Text(Api.instance.user?['name'] ?? '', style: const TextStyle(fontSize: 13))),
          IconButton(
            icon: const Icon(Icons.logout),
            onPressed: () async {
              await Api.instance.logout();
              widget.onLogout();
            },
          ),
        ],
      ),
      body: pages[_tab],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.chat_bubble_outline), label: 'Ask'),
          NavigationDestination(icon: Icon(Icons.report_problem_outlined), label: 'Report'),
          NavigationDestination(icon: Icon(Icons.build_outlined), label: 'Work orders'),
        ],
      ),
    );
  }
}
