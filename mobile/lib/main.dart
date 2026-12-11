import 'package:flutter/material.dart';
import 'core/constants.dart';
import 'core/player_controller.dart';
import 'ui/home_shell.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const TradMobileApp());
}

class TradMobileApp extends StatefulWidget {
  final bool autoScan;

  const TradMobileApp({super.key, this.autoScan = true});

  @override
  State<TradMobileApp> createState() => _TradMobileAppState();
}

class _TradMobileAppState extends State<TradMobileApp> {
  late final TradPlayerController _controller;

  @override
  void initState() {
    super.initState();
    _controller = TradPlayerController();
    _controller.initialize(autoScan: widget.autoScan);
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        final pal = _controller.palette;
        return MaterialApp(
          title: appName,
          debugShowCheckedModeBanner: false,
          theme: pal.toThemeData(),
          home: HomeShell(controller: _controller),
        );
      },
    );
  }
}
