# What Open Maker can't do yet

- **Other computers.** It only draws where it has a locked box: on a Mac, on Windows, and on Linux with an x86-64 processor. It was tried on Apple silicon, not on an Intel Mac, and on one computer with Windows 11. The version for Linux is new. [What doesn't work on Windows yet](install.md#on-windows)
- **Strength.** It can't tell you how much weight something will hold, and we haven't tested that either.
- **In use is a scene, not a test.** Open Maker works out how your design moves from its program, and draws the desk, the light, the fire and the water around it. It doesn't work out whether the motor is strong enough, or whether the thing stands safely. So far it knows three places: a desk, a window sill and the floor. The joints of a design, like the arm of a lamp, don't move there yet.
- **Thin walls.** The print check looks at whether your design is in one piece, how many pieces there are and how much of a gap is between them, how it stands on the bed, whether it needs supports, and whether it fits your printer. It doesn't measure how thick the walls are. Please look at your design in your slicer before you print it.
- **Several colours in one part.** Each part has one colour. If you want a red hat with a white ball, they have to be two parts that fit together, and your AI knows that. You don't need a multi-colour printer for it: print the parts one colour after the other. The 3MF file says which filament each part is. The STL and STEP files don't.
- **Hinges.** Open Maker measures the gap between pieces that are printed together, and it notices when a hinge is stuck. Whether yours really turns also depends on your printer, so print one before you rely on it.
- **Lots of parts.** You can use more than twelve named parts. Large assemblies may run out of drawing time or memory. Screws and other things you'd buy don't count as parts.
- **Designs from other people.** You can look at them and use their files, but Open Maker won't run their programs on your computer.
- **Woven and lattice shapes.** Lots of fine strips running over and under each other often don't turn into a solid shape. Your AI will tell you when that happens and suggest something simpler.
- **Drawings, sheet metal and circuits.** Open Maker makes solid shapes. It can't make a technical drawing with dimensions, unfold bent sheet metal or lay out electronics.
