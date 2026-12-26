"""A design in several parts: a box and its lid, a lamp and its shade, a stand in two halves.

A program gives them back with their names, each where it sits when everything is put together. Everything else is worked
out here, from the shapes alone:

* ``named``    what is said about each part, and which triangles of the design are its own
* ``proven``   the parts out of the locked box, each looked at whether it is closed
* ``rays``     where straight lines enter and leave a part. All measuring is done with these
* ``apart``    in which direction each part comes off, in which order, and how a lid opens
* ``fit``      whether two parts overlap, and how much air there is between them
* ``measure``  both of these for one version, found out once
* ``bed``      each part turned onto the side it is printed on, side by side
* ``save``     3MF with every part as an object of its own, STL for each part
* ``printing`` how the design wants its parts printed, and what a slicer reads of that from the 3MF
* ``look``     "Will it print?" for each part, and the pictures that the AI gets
* ``turn``     what a message to the AI needs, whether a design has parts or not
* ``page``     what the page asks the server for

Nothing in here runs a program or knows of an AI. A design in one part never comes here.
"""
